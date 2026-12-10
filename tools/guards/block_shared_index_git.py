"""Claude Code PreToolUse hook: in the shared main checkout, refuse git commands that commit outside
tools/safe_commit.py, write the shared index, discard other sessions' working files, or move the branch backwards.

Why (docs/research/TODO_TRACKING.md section 4): many sessions edit one checkout at once. A commit whose tree was read
before another commit landed reverts that commit (2026-11-29 91967b7 -> eed15d3; 2026-12-06 751e7279 removed
209499e5's hs_act.py, 1,700 lines, 5 s after it landed). A plain `git commit` has that window even with a private
index. Plain `git add` / `git commit` also stage other sessions' lines (2026-11-22 a6531e0; 80389fe0 -> 1dcb5f67). The
one way to commit there is `py -3 -I tools/safe_commit.py`, and `safe_commit.py --install-hook` adds a git pre-commit
hook that refuses plain commits whatever runs them. Only this project's main checkout is checked: linked worktrees
(`.git` is a file) and other clones inside the project (work/publish, work/cvhdmods_pr) work as usual. Index-only
resets (`git reset -q`, `git reset -q -- PATHS`) are allowed: they clear stale entries.

It also refuses the Write tool on an existing shared log or ledger (CHANGELOG.md, start-here files, the test results,
the ledgers): a whole-file write from an older copy drops other sessions' lines (2026-11-30 57d583bb, 2026-12-01
b6c65ab1). Edit changes only the lines it names.

Commands are read the way the shells read them: quotes, heredoc and here-string bodies (data, not commands),
comments, `$(...)` and backticks, `bash -c` / `powershell -Command` / `cmd /c` / `eval` bodies, loops and blocks,
`cd` (Git Bash /c/... paths too) and `git -C`. It catches mistakes, not intent: a script that runs git by itself gets
through (the pre-commit hook still stops its commits). Emergency: HOD_ALLOW_PLAIN_COMMIT=1, which the hook honours too.

Wire-up (the user's choice): .claude/settings.json, hooks.PreToolUse, matcher "Bash|PowerShell|Write", command
`py -3 -I tools/guards/block_shared_index_git.py`. Exit code 2 blocks the call and shows the reason to the session.
`--selftest` runs the built-in cases. Any error inside the guard lets the call through.
"""
import json
import os
import re
import sys

HINT = ("Commit with `py -3 -I tools/safe_commit.py -m \"...\" --file/--grep-hunks/--patch ...` "
        "(docs/research/TODO_TRACKING.md section 4). Worktrees are not affected.")
SHARED_FILES = re.compile(r"^(CHANGELOG\.md|docs/start_here/[^/]+\.md|docs/start_here/enemy_maker_scripts/"
                          r"(game-test-results|owed-game-tests)\.md|docs/research/TEST_STATUS_INDEX\.md|"
                          r"docs/research/proxy_notes/KNOWN_BUGS(_HISTORY)?\.md)$")
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_.-]*)\2")
# shells whose argument is a command: (flag that precedes it, read it as PowerShell/cmd, the body is one word)
NESTED = {"bash": ("c", False, True), "sh": ("c", False, True), "zsh": ("c", False, True), "dash": ("c", False, True),
          "powershell": ("command", True, False), "pwsh": ("command", True, False), "cmd": ("/c", True, False)}
SEPARATORS = ";\n|&{}"
SUB_OPEN, SUB_CLOSE = "\0(", "\0)"   # markers around a bash subshell: a cd or export inside ends with it


def segments(cmd, ps):
    """The simple commands in cmd, with SUB_OPEN / SUB_CLOSE around bash subshells."""
    return parse(cmd, 0, ps)[0]


def parse(cmd, i, ps, nested=False):
    """(simple commands, index after the end) of cmd from i: to the end, or, nested, to the ")" that closes a "$(".
    Heredoc and here-string bodies and comments are dropped. The bodies of $(...), backticks and (...) come out as
    commands of their own; in bash they sit between SUB_OPEN and SUB_CLOSE (PowerShell has no subshells)."""
    segs, cur, docs = [], [], []
    esc = "`" if ps else "\\"
    n, q, depth = len(cmd), None, 0

    def flush():
        s = "".join(cur).strip()
        if s:
            segs.append(s)
        cur.clear()

    def sub(j):   # the "(" of a "$(" at j: parse to its ")", heredocs and quotes inside included
        inner, k = parse(cmd, j + 1, ps, True)
        segs.extend(inner if ps else [SUB_OPEN] + inner + [SUB_CLOSE])
        cur.append("$()")
        return k

    def ticks(j):   # a bash `...` at j
        k = cmd.find("`", j + 1)
        k = n if k < 0 else k
        segs.extend([SUB_OPEN] + parse(cmd[j + 1:k], 0, ps)[0] + [SUB_CLOSE])
        cur.append("``")
        return k + 1

    while i < n:
        c = cmd[i]
        if q == "'":
            cur.append(c)
            if c == "'":
                if ps and cmd[i + 1:i + 2] == "'":
                    cur.append("'")
                    i += 1
                else:
                    q = None
            i += 1
            continue
        if q == '"':
            if c == esc and i + 1 < n:
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            if c == "$" and cmd[i + 1:i + 2] == "(":
                i = sub(i + 1)
                continue
            if c == "`" and not ps:
                i = ticks(i)
                continue
            cur.append(c)
            if c == '"':
                q = None
            i += 1
            continue
        # outside quotes
        if c == esc and i + 1 < n:
            if cmd[i + 1] in "\r\n":   # line continuation
                i += 2 if cmd[i + 1] == "\n" or cmd[i + 2:i + 3] != "\n" else 3
                continue
            cur.append(cmd[i:i + 2])
            i += 2
            continue
        if ps and c == "@" and cmd[i + 1:i + 2] in ("'", '"') and cmd[i + 2:].lstrip(" \t")[:1] in ("\n", "\r"):
            end = re.compile(r"\n[ \t]*" + re.escape(cmd[i + 1]) + "@").search(cmd, i + 2)
            cur.append("HERESTRING")
            i = end.end() if end else n
            continue
        if ps and cmd.startswith("<#", i):
            j = cmd.find("#>", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "'\"":
            q = c
            cur.append(c)
            i += 1
            continue
        if not ps and cmd.startswith("<<<", i):   # a here-string, not a heredoc: no body lines follow
            cur.append("<<<")
            i += 3
            continue
        if not ps and cmd.startswith("<<", i):
            m = HEREDOC.match(cmd, i)
            if m:
                docs.append((m.group(1) == "-", m.group(3)))
                cur.append(m.group(0))
                i = m.end()
                continue
        if c == "#" and (not cur or cur[-1][-1:].isspace()):
            j = cmd.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "$" and cmd[i + 1:i + 2] == "{":
            j = cmd.find("}", i)
            j = n if j < 0 else j
            cur.append(cmd[i:j + 1])
            i = j + 1
            continue
        if c == "$" and cmd[i + 1:i + 2] == "(":
            i = sub(i + 1)
            continue
        if c == "`" and not ps:
            i = ticks(i)
            continue
        if c == "&" and (cmd[i - 1:i] == ">" or cmd[i + 1:i + 2] == ">"):   # 2>&1, &>file
            cur.append(c)
            i += 1
            continue
        if c == "(":
            flush()
            if not ps:
                segs.append(SUB_OPEN)
            depth += 1
            i += 1
            continue
        if c == ")":
            flush()
            if depth == 0 and nested:
                return segs, i + 1
            if depth > 0:
                depth -= 1
                if not ps:
                    segs.append(SUB_CLOSE)
            i += 1
            continue
        if c in SEPARATORS:
            flush()
            if c == "\n" and docs:   # heredoc bodies start on the next line
                for strip_tabs, word in docs:
                    while i < n:
                        j = cmd.find("\n", i + 1)
                        line = cmd[i + 1:n if j < 0 else j].rstrip("\r")
                        i = n if j < 0 else j
                        if (line.lstrip("\t") if strip_tabs else line) == word:
                            break
                docs.clear()
            i += 1
            continue
        cur.append(c)
        i += 1
    flush()
    if not ps:
        segs += [SUB_CLOSE] * depth
    return segs, n


def words(seg, ps):
    """The words of one simple command, quotes removed."""
    res, cur, q, has, i = [], [], None, False, 0
    esc = "`" if ps else "\\"
    while i < len(seg):
        c = seg[i]
        if q == "'":
            if c == "'":
                if ps and seg[i + 1:i + 2] == "'":
                    cur.append("'")
                    i += 2
                    continue
                q = None
            else:
                cur.append(c)
            i += 1
            continue
        if q == '"':
            if c == esc and i + 1 < len(seg) and (ps or seg[i + 1] in '$`"\\\n'):
                cur.append(seg[i + 1])
                i += 2
                continue
            if c == '"':
                q = None
            else:
                cur.append(c)
            i += 1
            continue
        if c in "'\"":
            q, has = c, True
        elif c == esc and i + 1 < len(seg):
            cur.append(seg[i + 1])
            has = True
            i += 1
        elif c.isspace():
            if cur or has:
                res.append("".join(cur))
            cur, has = [], False
        else:
            cur.append(c)
            has = True
        i += 1
    if cur or has:
        res.append("".join(cur))
    return res


def prog(word):
    b = re.split(r"[/\\]", word)[-1].lower()
    return b[:-4] if b.endswith(".exe") else b


def resolve(p, base):
    """An absolute path for a cd / -C target; None when the shell would expand it (a variable) or base is unknown."""
    if re.search(r"[$%`]", p) or (p.startswith("~") and p[1:2] not in ("", "/", "\\")):
        return None
    p = os.path.expanduser(p)
    m = re.match(r"^/([a-zA-Z])(?=/|$)", p)
    if m and os.name == "nt":   # Git Bash: /c/Users -> C:/Users
        p = m.group(1).upper() + ":/" + p[2:].lstrip("/")
    if os.path.isabs(p):
        return os.path.normpath(p)
    return os.path.normpath(os.path.join(base, p)) if base else None


def project_main_root():
    """This project's main checkout: the folder above tools/guards, or, when this copy runs from a linked worktree,
    the checkout that owns it (its `.git` file says gitdir: <main>/.git/worktrees/<name>)."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    g = os.path.join(here, ".git")
    if os.path.isfile(g):
        try:
            with open(g, encoding="utf-8") as f:
                line = f.read().strip()
        except OSError:
            return here
        if line.startswith("gitdir:"):
            gd = line[7:].strip()
            gd = os.path.normpath(gd if os.path.isabs(gd) else os.path.join(here, gd))
            return os.path.dirname(os.path.dirname(os.path.dirname(gd)))
    return here


MAIN_ROOT = os.path.normcase(os.path.normpath(project_main_root()))


def checkout_root(path):
    """(root, is_main) of the checkout holding path: is_main only for this project's main checkout. A linked
    worktree (`.git` is a file) or another clone nested inside the project is not main. (None, False) outside git."""
    p = os.path.abspath(path)
    while True:
        g = os.path.join(p, ".git")
        if os.path.isdir(g):
            return p, os.path.normcase(os.path.normpath(p)) == MAIN_ROOT
        if os.path.isfile(g):
            return p, False
        up = os.path.dirname(p)
        if up == p:
            return None, False
        p = up


def main_checkout(path):
    """True for the main checkout, and for an unknown place (fail safe)."""
    return True if path is None else checkout_root(path)[1]


def check_write(file_path):
    """The reason to block a Write of file_path, or None."""
    if not file_path or not os.path.isfile(file_path):
        return None
    root, is_main = checkout_root(os.path.dirname(os.path.abspath(file_path)))
    if not is_main:
        return None
    r = os.path.relpath(os.path.abspath(file_path), root).replace("\\", "/")
    if SHARED_FILES.match(r):
        return ("%s is shared: other sessions add lines to it while you work, and a whole-file Write from your "
                "copy drops theirs. Use Edit (re-read the lines first)" % r)
    return None


def git_parts(args):
    """(-C dir or None, subcommand, its args) from the words after `git`."""
    cdir, k = None, 0
    while k < len(args):
        a = args[k]
        if a == "-C" and k + 1 < len(args):
            cdir, k = args[k + 1], k + 2
        elif a == "-c" and k + 1 < len(args):
            k += 2
        elif a.startswith("-"):
            k += 1
        else:
            break
    if k >= len(args):
        return cdir, "", []
    return cdir, args[k], args[k + 1:]


def skips_hooks(args):
    """`git commit` args that skip the pre-commit hook (--no-verify, or -n in a group of short flags)."""
    k = 0
    while k < len(args):
        a = args[k]
        if a == "--no-verify":
            return True
        if a == "--":
            return False
        if re.fullmatch(r"-[a-zA-Z]+", a):
            for x, ch in enumerate(a[1:]):
                if ch == "n":
                    return True
                if ch in "mFCct":   # takes a value: the rest of the group, or the next word
                    if x == len(a) - 2:
                        k += 1
                    break
        k += 1
    return False


def verdict(sub, args, private, allow, where=None):
    joined = " ".join(args)
    pos = [a for a in args if not a.startswith("-")]
    if sub == "commit":
        if "--amend" in args:
            return "amending rewrites a commit others may already build on"
        if skips_hooks(args):
            return "--no-verify skips the hook that refuses plain commits"
        if not allow:
            return ("a plain `git commit` here can revert a commit that landed after its index was read (a private "
                    "index does not close that window) and can carry other sessions' staged lines")
        return None
    if sub in ("add", "rm", "mv", "read-tree", "update-index") and not private:
        return "`git %s` writes the shared index" % sub
    if sub == "apply" and ("--cached" in args or "--index" in args) and not private:
        return "`git apply --cached/--index` writes the shared index"
    if sub == "stash":
        return None if pos[:1] in (["list"], ["show"]) else \
            "`git stash` takes every session's uncommitted work out of the working tree"
    if sub == "reset":
        if re.search(r"(^|\s)--(hard|keep|merge|soft)\b", joined):
            return "`git reset %s` moves the branch or the working tree" % joined
        # without "--", a word that is not HEAD and not an existing path may be a commit: that moves the branch
        if "--" not in args and [p for p in pos if p != "HEAD" and not (where and os.path.exists(os.path.join(where, p)))]:
            return "`git reset <commit>` without `-- <paths>` moves the branch (index-only: `git reset -q -- PATHS`)"
        return None
    if sub in ("checkout", "switch"):
        return "`git %s` switches branches or overwrites working files other sessions are editing" % sub
    if sub == "checkout-index" and not any(a.startswith("--prefix") for a in args):
        return "`git checkout-index` overwrites working files other sessions are editing"
    if sub == "restore":
        staged = worktree = False
        for a in args:
            if a in ("--staged", "--worktree"):
                staged, worktree = staged or a == "--staged", worktree or a == "--worktree"
            elif re.fullmatch(r"-[a-zA-Z]+", a):
                staged, worktree = staged or "S" in a, worktree or "W" in a
        if not staged or worktree:
            return "`git restore` of working files overwrites other sessions' edits"
        return None
    if sub == "clean" and any(re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*|--force", a) for a in args):
        return "`git clean -f` deletes untracked files of every session"
    if sub in ("rebase", "merge", "pull", "cherry-pick", "revert", "am"):
        return "`git %s` writes the shared index and working tree: do it in a worktree, or fix forward with " \
               "safe_commit" % sub
    if sub == "update-ref" and ("-d" in args or "--stdin" in args or len(pos) < 3):
        return "`git update-ref` without an old value can move the branch backwards and drop commits"
    if sub == "symbolic-ref" and len(pos) >= 2:
        return "`git symbolic-ref` with a target points HEAD at another branch"
    if sub == "branch" and any(a in ("-f", "--force", "-D", "-M", "-C") for a in args):
        return "forcing a branch can drop commits"
    return None


def note_assign(word, st):
    """export / set / $env: assignments that stay for the rest of the command."""
    name, _, value = word.partition("=")
    name = name.strip()
    if name.lower().startswith("$env:"):
        name = name[5:]
    if name.upper() == "GIT_INDEX_FILE" and value.strip():
        st["private"] = True
    if name.upper() == "HOD_ALLOW_PLAIN_COMMIT":
        st["allow"] = value.strip() == "1"


def check_words(w, st, ps):
    if not w:
        return None
    head = w[0]
    if head == "export" or head.lower() == "set":
        for x in w[1:]:
            note_assign(x, st)
        return None
    if head.lower().startswith("$env:"):
        note_assign(head + ("=" + "".join(w[2:3]) if len(w) > 1 and w[1] == "=" else ""), st)
        return None
    p0 = prog(head)
    if p0 in ("popd", "pop-location"):
        if st["dirs"]:
            st["target"], st["dirs"] = st["dirs"][-1], st["dirs"][:-1]
        return None
    if p0 in ("cd", "set-location", "pushd", "sl", "chdir", "push-location"):
        args = []
        for x in w[1:]:
            k = min([x.find(c) for c in "<>" if c in x], default=-1)
            if k >= 0:   # a redirection ends the path: `cd dir 2>/dev/null`, `pushd dir > $null`, `cd dir>nul`
                if not re.fullmatch(r"\d*|\*|&", x[:k]):
                    args.append(x[:k])
                break
            if x.lower() in ("-path", "-literalpath", "/d") or (x == "--" and not args):
                continue
            args.append(x)
        # several words: cmd takes the rest of the line (`cd /d C:\a b`); bash would refuse, so no harm
        if args:
            new = resolve(" ".join(args), st["target"])
        elif p0 == "cd" and not ps:
            new = os.path.expanduser("~")   # bash `cd` alone goes home
        else:   # unknown (fail safe): a PowerShell `(...)` argument was cut off, or `pushd` alone swaps places
            new = None
        if p0 in ("pushd", "push-location"):
            st["dirs"] = st["dirs"] + (st["target"],)
        st["target"] = new
        return None
    for k, x in enumerate(w):
        p = prog(x)
        if p in NESTED:
            flag, nps, one = NESTED[p]
            for m in range(k + 1, len(w)):
                y = w[m].lower()
                hit = (re.fullmatch(r"-[a-z]*c[a-z]*", y) if flag == "c" else
                       y in ("/c", "/k") if flag == "/c" else
                       (len(y) >= 2 and "-command".startswith(y)))
                if hit:
                    body = (w[m + 1] if m + 1 < len(w) else "") if one else " ".join(w[m + 1:])
                    return check(body, None, nps, dict(st))
        if p in ("eval", "invoke-expression", "iex"):
            return check(" ".join(w[k + 1:]), None, ps, dict(st))
        if p == "git":
            pre = w[:k]
            private = st["private"] or any(re.match(r"GIT_INDEX_FILE=\S", y) for y in pre)
            allow = st["allow"] or "HOD_ALLOW_PLAIN_COMMIT=1" in pre
            cdir, sub, args = git_parts(w[k + 1:])
            where = resolve(cdir, st["target"]) if cdir else st["target"]
            if not main_checkout(where):
                return None
            return verdict(sub, args, private, allow, where)
    return None


def check(cmd, cwd, ps=False, state=None):
    """The reason to block cmd, or None. cwd None (inside a nested shell) keeps the state's place."""
    st = state if state is not None else {"target": cwd or os.getcwd(), "private": False, "allow": False,
                                          "dirs": ()}
    saved = []
    for seg in segments(cmd, ps):
        if seg == SUB_OPEN:
            saved.append(dict(st))
        elif seg == SUB_CLOSE:
            if saved:   # a subshell's cd and exports end with it
                back = saved.pop()
                st.clear()
                st.update(back)
        else:
            why = check_words(words(seg, ps), st, ps)
            if why:
                return why
    return None


def handle(data):
    """(exit code, message) for one PreToolUse event."""
    if not isinstance(data, dict) or not isinstance(data.get("tool_input"), dict):
        return 0, None
    ti = data["tool_input"]
    if data.get("tool_name") == "Write":
        why = check_write(ti.get("file_path") or "")
        return (2, "BLOCKED: %s.\n" % why) if why else (0, None)
    cmd = ti.get("command")
    if not isinstance(cmd, str) or "git" not in cmd.lower():
        return 0, None
    why = check(cmd, data.get("cwd") or os.getcwd(), ps=data.get("tool_name") == "PowerShell")
    return (2, "BLOCKED in the shared checkout: %s. %s\n" % (why, HINT)) if why else (0, None)


def selftest():
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    outside = os.path.dirname(here)
    unix = "/" + here[0].lower() + here[2:].replace("\\", "/").replace(" ", "\\ ")
    B, P = False, True
    cases = [
        ("git status", B, None), ("git log --oneline -5", B, None), ("git diff HEAD -- a.py", B, None),
        ("git commit -m x", B, "block"), ("git add tools/x.py", B, "block"),
        ("git commit --amend --no-edit", B, "block"), ("GIT_INDEX_FILE=.git/i git add x", B, None),
        ("GIT_INDEX_FILE=.git/i git add x && GIT_INDEX_FILE=.git/i git commit -m y", B, "block"),
        ("export GIT_INDEX_FILE=/tmp/i; git read-tree HEAD; git add x", B, None),
        ("export GIT_INDEX_FILE=/tmp/i; git commit -F msg", B, "block"),
        ("GIT_INDEX_FILE=.git/i git read-tree HEAD; git add x", B, "block"),
        ("GIT_INDEX_FILE=.git/i; git add x", B, "block"),
        ("HOD_ALLOW_PLAIN_COMMIT=1 git commit -m x", B, None),
        ("HOD_ALLOW_PLAIN_COMMIT=1 git commit --no-verify -m x", B, "block"),
        ("HOD_ALLOW_PLAIN_COMMIT=1 git commit -nm x", B, "block"),
        ("HOD_ALLOW_PLAIN_COMMIT=1 git commit -m 'no -n here'", B, None),
        ("git stash", B, "block"), ("git stash list", B, None), ("git stash show -p", B, None),
        ("git stash pop", B, "block"), ("git reset --hard HEAD", B, "block"), ("git reset HEAD~1", B, "block"),
        ("git reset -q", B, None), ("git reset", B, None), ("git reset -q -- CHANGELOG.md", B, None),
        ("git reset -q abc123 -- a.md", B, None), ("git restore --staged -- a.md", B, None),
        ("git restore a.md", B, "block"), ("git checkout -- .", B, "block"), ("git checkout main", B, "block"),
        ("git switch -c x", B, "block"), ("git clean -fd", B, "block"), ("git clean -n", B, None),
        ("git merge feature", B, "block"), ("git cherry-pick abc", B, "block"),
        ("git update-ref refs/heads/main abc", B, "block"), ("git update-ref refs/heads/main new old", B, None),
        ("git branch -f main abc", B, "block"), ("git branch -a", B, None),
        ("git read-tree HEAD", B, "block"), ("git update-index --add x", B, "block"),
        ("git apply --cached p.patch", B, "block"), ("git apply p.patch", B, None),
        ("GIT_INDEX_FILE=.git/i git apply --cached p.patch", B, None),
        ('py -3 -I tools/safe_commit.py -m "Fix x\ngit add is no longer needed" --file a.py', B, None),
        ('py -3 -I tools/safe_commit.py -m "git commit is not used; git add either" --file a.py', B, None),
        ("cat > notes.md <<'EOF'\ngit add x\ngit commit -m y\nEOF\ngit status", B, None),
        ("cat > notes.md <<EOF\ngit add x\nEOF\ngit add y", B, "block"),
        ("cat <<-EOF > n.md\n\tgit add x\n\tEOF\necho done", B, None),
        ("# git add x\ngit status", B, None), ("git log --grep=\"git commit\"", B, None),
        ("git -C . commit -m x", B, "block"), ("echo hi && git add -A", B, "block"),
        ("git show HEAD:a.py > a.orig 2>&1", B, None), ("for f in a b; do git add \"$f\"; done", B, "block"),
        ("if true; then git commit -m x; fi", B, "block"), ("bash -c \"git commit -m x\"", B, "block"),
        ("sh -c 'git add x'", B, "block"), ("bash -lc 'git status'", B, None), ("x=$(git add a)", B, "block"),
        ("echo \"$(git commit -m x)\"", B, "block"), ("echo `git add x`", B, "block"),
        ("echo \"$(git log -1)\"", B, None), ("ls | xargs git add", B, "block"), ("eval \"git add x\"", B, "block"),
        ("echo ${HOME} && git status", B, None),
        ("$env:GIT_INDEX_FILE='C:\\t\\i'; git read-tree HEAD; git add x", P, None),
        ("$env:GIT_INDEX_FILE = 'C:\\t\\i'; git add x", P, None),
        ("$env:GIT_INDEX_FILE='C:\\t\\i'; git commit -m y", P, "block"),
        ("git commit -m @'\nmulti\n'@", P, "block"),
        ("@'\ngit commit -m x\n'@ | Set-Content notes.md", P, None),
        ("foreach ($f in $files) { git add $f }", P, "block"), ("& git commit -m x", P, "block"),
        ("& 'C:\\Program Files\\Git\\cmd\\git.exe' add x", P, "block"),
        ("powershell -Command \"git commit -m x\"", P, "block"), ("cmd /c \"git add x\"", P, "block"),
        ("git log --format='%H' -1; Write-Output 'git add later'", P, None), ("<# git add x #> git status", P, None),
        ("py -3 -I tools/safe_commit.py -m \"a`\"b; git add c\" --file a.py", P, None),
        ("py -3 -I tools/safe_commit.py -m 'it''s; git add c' --file a.py", P, None),
        ("msg=\"$(cat <<'EOF'\nDon't break\nEOF\n)\"; git add x; git commit -m \"$msg\"", B, "block"),
        ("msg=\"$(cat <<'EOF'\nDon't break; git add x\nEOF\n)\"; py -3 -I tools/safe_commit.py -m \"$msg\"", B, None),
        ("x=\"$(echo \"a)b\")\"; git add y", B, "block"), ("(cd /tmp && git add x); git add y", B, "block"),
        ("(export GIT_INDEX_FILE=/tmp/i; git add a); git add b", B, "block"),
        ("export GIT_INDEX_FILE=/tmp/i; (git add a); git add b", B, None),
        ("git reset HEAD tools/safe_commit.py", B, None), ("git reset tools/safe_commit.py", B, None),
        ("git reset no_such_branch_xyz", B, "block"), ("git restore -S tools/safe_commit.py", B, None),
        ("git restore -SW a", B, "block"), ("git checkout-index -a -f", B, "block"),
        ("git checkout-index -a --prefix=/tmp/x/", B, None), ("pushd /tmp; popd; git add x", B, "block"),
        ("cmd /c \"cd /d %s && git add x\"" % os.path.dirname(here), P, None),
        ("cat <<< \"hi\"\ngit add y", B, "block"), ("cat <<< 'git add x'\ngit status", B, None),
        ("cat <<<\"$x\" > f.txt; git add y", B, "block"),
    ]
    bad = 0
    for cmd, ps, want in cases:
        got = check(cmd, here, ps)
        if (got is not None) != (want is not None):
            bad += 1
            print("FAIL %-72r -> %s" % (cmd, got))
    places = [("git add x", outside, B, None), ("cd %s && git add x" % unix, outside, B, "block"),
              ("cd \"$WT\" && git add x", outside, B, "block"),
              ("git -C \"%s\" add x" % here, outside, B, "block"),
              ("Set-Location \"%s\"; git add x" % here, outside, P, "block"),
              ("cmd /c \"cd /d %s && git add x\"" % here, outside, P, "block"),
              ("git commit -m x", os.path.join(here, "work"), B, "block"),
              ("cd %s 2>/dev/null && git add x" % unix, outside, B, "block"),
              ("cd %s>/dev/null && git add x" % unix, outside, B, "block"),
              ("pushd %s > /dev/null; git add x; popd > /dev/null" % unix, outside, B, "block"),
              ("cd -- %s && git add x" % unix, outside, B, "block"),
              ("Set-Location \"%s\" > $null; git add x" % here, outside, P, "block"),
              ("Set-Location (Join-Path $root 'tools'); git add x", outside, P, "block"),
              ("cd && git add x", here, B, None)]
    for nested in ("work/cvhdmods_pr", "work/publish"):   # other clones inside the project are not main
        if os.path.isdir(os.path.join(here, nested, ".git")):
            places += [("git commit -m x", os.path.join(here, nested), B, None),
                       ("cd %s 2>/dev/null && git commit -m x" % nested, here, B, None),
                       ("cd %s>/dev/null && git add -A" % nested, here, B, None),
                       ("pushd %s > /dev/null && git add -A && git commit -m x; popd >/dev/null" % nested, here, B,
                        None),
                       ("cd -- %s && git add -A" % nested, here, B, None),
                       ("Set-Location %s 2>$null; git commit -m x" % nested.replace("/", "\\"), here, P, None)]
    for cmd, cwd, ps, want in places:
        got = check(cmd, cwd, ps)
        if (got is not None) != (want is not None):
            bad += 1
            print("FAIL %-72r in %s -> %s" % (cmd, cwd, got))
    writes = [(os.path.join(here, "CHANGELOG.md"), "block"),
              (os.path.join(here, "docs", "start_here", "MAIN_COORDINATOR_START_HERE.md"), "block"),
              (os.path.join(here, "tools", "safe_commit.py"), None),
              (os.path.join(here, "docs", "start_here", "NO_SUCH_FILE.md"), None)]
    for path, want in writes:
        got = check_write(path)
        if (got is not None) != (want is not None):
            bad += 1
            print("FAIL Write %s -> %s" % (path, got))
    events = [([1], 0), ({"tool_name": "Bash", "tool_input": "x"}, 0),
              ({"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}, "cwd": here}, 2),
              ({"tool_name": "PowerShell", "tool_input": {"command": "git status"}, "cwd": here}, 0)]
    for data, want in events:
        if handle(data)[0] != want:
            bad += 1
            print("FAIL event %r" % (data,))
    total = len(cases) + len(places) + len(writes) + len(events)
    print("selftest: %d cases, %d failed" % (total, bad))
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    try:
        code, msg = handle(json.load(sys.stdin))
    except Exception:   # a guard error must not block work
        return 0
    if msg:
        sys.stderr.write(msg)
    return code


if __name__ == "__main__":
    sys.exit(main())
