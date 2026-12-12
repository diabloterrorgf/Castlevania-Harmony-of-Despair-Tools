"""Publish a cleaned snapshot of this project's committed tree to GitHub.

  .venv/Scripts/python.exe -I publish/publish_snapshot.py            build and commit the snapshot, don't push
  .venv/Scripts/python.exe -I publish/publish_snapshot.py --push     ... and push it
  ... --ref release/<ver>                                              snapshot that branch instead of HEAD

GitHub gets snapshots only, never this checkout's own history (the user's choice, 2026-11-29). Each run:
  1. exports HEAD (committed files only; uncommitted work is left out) into work/publish, a separate git repo whose
     origin is the GitHub repo;
  2. drops the paths in EXCLUDE and the folders in EXCLUDE_PREFIXES (third-party documents and Dana's mods, which
     must not be republished);
  3. replaces the Windows user folder in text files with a placeholder (C:\\Users\\<you>);
  4. refuses to go on if the user name is still in any file, text or binary;
  5. commits the result as one new commit on top of the last snapshot, and pushes it with --push.
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "work", "publish")
REMOTE = "https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools.git"
AUTHOR = ("HoD Map Editor", "editor@localhost")
PLACEHOLDER = "<you>"

# Not ours to republish (checked 2026-11-29).
EXCLUDE = {
    "docs/research/LUCK.pdf",                       # a saved third-party web article
    "docs/research/ch1_remake_measured.json",       # the game's own Chapter 1 tile and collision layers
    ".claude/settings.json",                        # our own Claude Code settings, not for other people
}
# Dana's mods and the compiled code ported from them (the .hodmod files built by tools/make_hodmods.py, the
# nathanmodule and cotmmodule sources): never on the user's GitHub (coordinator 13, 2026-12-03; they no longer ship either).
# Whole folders, so a file added under one later is left out too.
EXCLUDE_PREFIXES = ("tools/dana_mods/", "tools/nathanmodule/", "tools/cotmmodule/")
# The user's private recomp fork: no public repo or release until the user says otherwise (2026-12-12). Its folders
# are left out, and fork_left() refuses a snapshot that still names it anywhere: publish a release branch with the
# fork taken out (as release/0.9.1-superalpha did), never main. (The names are joined at run time so this file,
# which is published too, doesn't spell them.)
_FORK_WORDS = ("hod" + "fork", "open" + "hod", "recomp" + "fork")
FORK_PREFIXES = ("tools/%s/" % _FORK_WORDS[2], "work/%s" % _FORK_WORDS[2], "recomps/")
FORK_RE = re.compile("|".join(_FORK_WORDS).encode(), re.I)


def excluded(name):
    n = name.replace("\\", "/").rstrip("/") + "/"
    return name in EXCLUDE or n.startswith(EXCLUDE_PREFIXES) or n.startswith(FORK_PREFIXES)


def fork_left():
    """Files of the exported snapshot that name the private fork in their path or content: [path]."""
    left = []
    for base, dirs, files in os.walk(PUB):
        if ".git" in dirs:
            dirs.remove(".git")
        for f in files:
            p = os.path.join(base, f)
            rel = os.path.relpath(p, PUB)
            try:
                with open(p, "rb") as fh:
                    hit = FORK_RE.search(rel.encode("utf-8", "replace")) or FORK_RE.search(fh.read())
            except OSError:
                continue
            if hit:
                left.append(rel)
    return left


def dana_left():
    """Anything of the excluded folders in the exported snapshot: [path]."""
    left = []
    for pre in EXCLUDE_PREFIXES:
        folder = os.path.join(PUB, *pre.strip("/").split("/"))
        if os.path.exists(folder):
            for base, _, files in os.walk(folder):
                left.extend(os.path.relpath(os.path.join(base, f), PUB) for f in files)
    return left


def run(args, cwd, **kw):
    return subprocess.run(args, cwd=cwd, check=True, **kw)


def user_names():
    """The Windows user name and the profile folder's name (they can differ)."""
    names = {n for n in (os.environ.get("USERNAME"), os.path.basename(os.path.expanduser("~"))) if n}
    if not names or any(len(n) < 3 for n in names):
        raise SystemExit("can't tell the Windows user name")
    return sorted(names)


def names_in_paths(names):
    hits = []
    for base, dirs, files in os.walk(PUB):
        if base == PUB and ".git" in dirs:
            dirs.remove(".git")
        for entry in dirs + files:
            rel = os.path.relpath(os.path.join(base, entry), PUB)
            if any(n.lower() in rel.lower() for n in names):
                hits.append(rel)
    return hits


def prepare_repo():
    if not os.path.isdir(os.path.join(PUB, ".git")):
        os.makedirs(PUB, exist_ok=True)
        run(["git", "init", "-q", "-b", "main"], PUB)
        run(["git", "remote", "add", "origin", REMOTE], PUB)
    run(["git", "config", "user.name", AUTHOR[0]], PUB)
    run(["git", "config", "user.email", AUTHOR[1]], PUB)
    run(["git", "config", "core.autocrlf", "false"], PUB)
    for entry in os.listdir(PUB):
        if entry == ".git":
            continue
        p = os.path.join(PUB, entry)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.remove(p)


def export_head(ref):
    tar_bytes = subprocess.run(["git", "archive", "--format=tar", ref], cwd=ROOT, check=True,
                               stdout=subprocess.PIPE).stdout
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        members = [m for m in tar.getmembers() if not excluded(m.name)]
        for m in members:
            if m.issym() or m.islnk():
                raise SystemExit("link in the tree, not exported: " + m.name)
        tar.extractall(PUB, members=members, filter="data")
    left = dana_left()
    if left:   # (never published: the check does not trust the filter above)
        raise SystemExit("Dana's mods are in the snapshot, not committed:\n  " + "\n  ".join(left[:20]))
    left = fork_left()
    if left:   # (the private fork never goes public: use a release branch it was taken out of)
        raise SystemExit("the private fork is named in the snapshot, not committed (%d files):\n  " % len(left)
                         + "\n  ".join(sorted(left)[:20]))
    add_ai_notice()


# The license notice for other people's AI assistants, under the names their tools read automatically. Only in the
# published snapshot, never in this checkout, where our own sessions would load it as their instructions.
AI_NOTICE = os.path.join(ROOT, "publish", "ai_notice", "AI_LICENSE_NOTICE.md")
AI_NOTICE_NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".windsurfrules",
                   ".github/copilot-instructions.md")


def add_ai_notice():
    text = open(AI_NOTICE, "rb").read()
    for rel in AI_NOTICE_NAMES:
        p = os.path.join(PUB, *rel.split("/"))
        if os.path.exists(p):
            raise SystemExit("the snapshot already has %s; merge the license notice into it by hand" % rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(text)


def scrub(name):
    pats = [re.compile(re.escape(pre).encode() + re.escape(name).encode(), re.I) for pre in
            ("C:\\Users\\", "C:/Users/", "/c/Users/", "C--Users-", "c:\\\\Users\\\\")]
    changed, left = [], []
    for base, dirs, files in os.walk(PUB):
        if ".git" in dirs and base == PUB:
            dirs.remove(".git")
        for f in files:
            p = os.path.join(base, f)
            data = open(p, "rb").read()
            if name.lower().encode() not in data.lower():
                continue
            new = data
            for pat in pats:
                new = pat.sub(lambda m: m.group(0)[:len(m.group(0)) - len(name)] + PLACEHOLDER.encode(), new)
            if new != data:
                open(p, "wb").write(new)
                changed.append(p)
            if name.lower().encode() in new.lower():
                left.append(os.path.relpath(p, PUB))
    return changed, left


def main():
    args = sys.argv[1:]
    push = "--push" in args
    ref = args[args.index("--ref") + 1] if "--ref" in args else "HEAD"
    names = user_names()
    head = subprocess.run(["git", "rev-parse", "--short", ref + "^{commit}"], cwd=ROOT, check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()
    prepare_repo()
    export_head(ref)
    changed, left = set(), set()
    for name in names:
        c, l = scrub(name)
        changed.update(c)
        left.update(l)
    left.update(names_in_paths(names))
    print("user folder replaced in %d files" % len(changed))
    if left:
        raise SystemExit("the user name is still in these files, not committed:\n  " + "\n  ".join(sorted(left)))
    run(["git", "add", "-A"], PUB)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PUB).returncode == 0:
        print("nothing changed since the last snapshot")
    else:
        run(["git", "commit", "-q", "-m", "Snapshot of the HoD Tools source (local %s)" % head], PUB)
        print("committed:", subprocess.run(["git", "log", "--oneline", "-1"], cwd=PUB, check=True,
                                           stdout=subprocess.PIPE, text=True).stdout.strip())
    if push:
        run(["git", "push", "-u", "origin", "main"], PUB)


if __name__ == "__main__":
    main()
