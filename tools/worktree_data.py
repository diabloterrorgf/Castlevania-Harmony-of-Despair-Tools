"""What a git worktree of this repository lacks for the tests: the folders and files that are not in git, brought in from the
main checkout. tools/run_all_tests.py does it by itself in a worktree and takes every joined folder off again at its end.

  py -3 -I tools/worktree_data.py on      join and copy what is missing (to run single tests by hand)
  py -3 -I tools/worktree_data.py off     take the joined folders off, and those a stopped test run left: ALWAYS before `git worktree remove` or deleting the
                                          worktree, which would otherwise empty the main checkout's own folders
  py -3 -I tools/worktree_data.py         what is joined, and what is missing in the main checkout too

JOIN: big folders the tests only read, as junctions (symbolic links elsewhere). COPY: small ones a test may write to, and
tools/bin, which the builds write to (a link to it from before 25 December 2026 is replaced by a copy).
The player's own game dumps in the main folder (some GB) are hard links: the tests only read them. No file that is there already
is touched, but a copied folder that lacks some gets them (git has two files of work/proxy_dev; a build by hand makes tools/bin), and
the main checkout is only read.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOIN = [".venv", "game", "external", "library", "toolchain/clang+llvm-20.1.8-x86_64-pc-windows-msvc",
        "toolchain/clang+llvm-22.1.8-x86_64-pc-windows-msvc", "toolchain/android-ndk-r30", "toolchain/ffmpeg", "tools/ffmpeg",
        "recomps/hodfork", "recomps/gamefiles", "work/xna"]
OWN = "tools/bin"   # (the helper programs, about 70 MB: a build in a worktree must not replace the main checkout's)
COPY = [OWN] + ["work/" + n for n in ("re", "nathan_module", "cvhdmods_dl", "proxy_dev", "wamr_build_2.4.6", "player_modules", "mod_kit_hosts",
                              "phone_libs", "test_mods", "host", "pc98_rusty")] + [
    "projects/ch1_remake.json", "examples/CVHD Blue Custom Music Pack 1 V2.zip", "tools/hodsense/hodsense.local.json"]
DUMPS = (".zip", ".7z", ".chd", ".rar", ".jar")   # (the player's own game files in the main folder: Castlevania ...)


def main_checkout(root=ROOT):
    """The main checkout's folder when `root` is a worktree, else None."""
    if not os.path.isfile(os.path.join(root, ".git")):   # (a folder in the main checkout)
        return None
    r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    top = os.path.dirname(os.path.normpath(r.stdout.strip())) if r.returncode == 0 else ""
    return top if top and os.path.isdir(os.path.join(top, "tools")) else None


def is_link(p):
    return os.path.isjunction(p) or os.path.islink(p)


def joined(root=ROOT):
    """The folders of JOIN that are links here (and tools/bin, joined by an older version)."""
    return [n for n in JOIN + [OWN] if is_link(os.path.join(root, n))]


def missing(top, root=ROOT):
    return [n for n in JOIN + COPY if not os.path.lexists(os.path.join(root, n)) and not os.path.lexists(os.path.join(top, n))]


def _link(a, b):
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(a, b)
    else:
        os.symlink(a, b)


def links_below(d):
    """Every link in the folder `d`, none of them followed."""
    out = []
    for b, dirs, _ in os.walk(d):
        for n in list(dirs):
            if is_link(os.path.join(b, n)):
                dirs.remove(n)
                out.append(os.path.join(b, n))
    return out


def _fill(a, b, deep):
    """Copies into the folder `b` what `a` has and it lacks: file by file, or (not deep) only whole entries, so that a helper program
    is never put together from two builds. Each under another name until it is whole."""
    os.makedirs(b, exist_ok=True)
    for n in os.listdir(a):
        x, y = os.path.join(a, n), os.path.join(b, n)
        if os.path.isdir(x) and (deep or not os.path.lexists(y)):
            if os.path.lexists(y):
                if os.path.isdir(y) and not is_link(y):
                    _fill(x, y, deep)
                continue
            shutil.rmtree(y + ".part", ignore_errors=True)
            shutil.copytree(x, y + ".part")
            os.rename(y + ".part", y)
        elif not os.path.lexists(y):
            shutil.copy2(x, y + ".part")
            os.replace(y + ".part", y)


def on(top, root=ROOT):
    """Brings in what is missing. -> the names of the folders joined now."""
    made = []
    for n in JOIN:
        a, b = os.path.realpath(os.path.join(top, n)), os.path.join(root, n)
        if os.path.isdir(a) and not os.path.lexists(b):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            _link(a, b)
            made.append(n)
    files = [n for n in os.listdir(top) if n.lower().endswith(DUMPS) or n.startswith("Castlevania")]
    for n in COPY + files:
        a, b = os.path.join(top, n), os.path.join(root, n)
        old = n == OWN and is_link(b)
        if n in COPY and os.path.isdir(a) and os.path.isdir(b) and not is_link(b):
            _fill(a, b, n != OWN)
            continue
        if not os.path.exists(a) or (os.path.lexists(b) and not old):
            continue
        os.makedirs(os.path.dirname(b), exist_ok=True)
        if n in files and os.path.isfile(a):
            try:
                os.link(a, b)
            except OSError:   # (another drive)
                shutil.copy2(a, b)
        elif os.path.isfile(a):
            shutil.copy2(a, b)
        else:   # (under another name until it is whole: a stopped copy is made again)
            shutil.rmtree(b + ".part", ignore_errors=True)
            shutil.copytree(a, b + ".part")
            if old:
                off([n], root)
            os.rename(b + ".part", b)
    return made


def off(names=None, root=ROOT):
    """Takes the links off (never what they lead to): JOIN's, and those of a test run that was stopped (work/all_tests: its copies of
    the tools and its content folder), or only `names`. -> the names taken off."""
    out = []
    for p in links_below(os.path.join(root, "work", "all_tests")) if names is None else []:
        os.rmdir(p) if os.path.isjunction(p) else os.unlink(p)
        out.append(os.path.relpath(p, root).replace(os.sep, "/"))
    for n in joined(root) if names is None else names:
        p = os.path.join(root, n)
        if is_link(p):
            os.rmdir(p) if os.path.isjunction(p) else os.unlink(p)
            out.append(n)
    return out


def main(argv):
    top = main_checkout()
    if top is None:
        print("%s is not a worktree: nothing to do" % ROOT)
        return 0 if not argv else 2
    if argv == ["on"]:
        print("joined: %s" % (", ".join(on(top)) or "nothing new"))
    elif argv == ["off"]:
        print("taken off: %s" % (", ".join(off()) or "nothing was joined"))
    elif argv:
        print(__doc__)
        return 2
    print("joined now: %s" % (", ".join(joined()) or "nothing"))
    lack = missing(top)
    if lack:
        print("not in the main checkout either: %s" % ", ".join(lack))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
