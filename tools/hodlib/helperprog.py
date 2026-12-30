"""The tools' own helper programs in tools/bin (not in git): which sources each was built from, and their builds.

Beside each program lies <program>.sources: one hash of the sources it was built from, and the program's size and time.
  state()   "own": built from this tree's sources; "other": from different ones; "unknown": no stamp, or the program was
            changed since (built by hand, say)
  ensure()  builds it unless it is "own"
A time alone can't tell: a program that came from another branch is often newer than this tree's sources.

tools/bin belongs to one tree. Where it is a link into another checkout (a worktree joined before 25 December 2026) no
build may write there: other sessions' tests run those programs (shared(); tools/ownbin.cmd for the build scripts)."""
import contextlib
import hashlib
import os
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
STAMP = ".sources"
SOURCE = (".h", ".c", ".cpp", ".inc", ".cmd")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHARED = ("tools/bin is a link into another checkout here, whose programs other tests run: nothing is built into it. "
          "`py -3 -I tools/worktree_data.py on` gives this worktree a tools/bin of its own")
_hashes = {}   # (the files with their sizes and times -> their hash: read again only when one changed)


class BuildError(Exception):
    """A helper program could not be built; the text says why."""


def shared(tools=TOOLS):
    p = os.path.join(tools, "bin")
    return os.path.islink(p) or getattr(os.path, "isjunction", os.path.islink)(p)


def below(folder, ends=SOURCE, skip=("tests", "test")):
    """The source files in `folder` and below it, without its tests."""
    out = []
    for d, dirs, names in os.walk(folder):
        dirs[:] = [x for x in dirs if x not in skip and x != "__pycache__"]
        out += [os.path.join(d, n) for n in names if n.endswith(ends)]
    return out


def engine(tools=TOOLS):
    """The proxy's behaviour engine and the headers it takes from beside it."""
    p = os.path.join(tools, "hodproxy")
    return below(p, (".h", ".c", ".inc"), ("tests", "test", "wamr", "proof")) + [os.path.join(p, "behaviour", "vendor", "flags.txt")]


def fork(tree):
    """OpenHoD's side of the same: every header of src/hod, the engine's Lua and wasm3, and items.cpp."""
    p = os.path.join(tree, "src", "hod")
    return below(p, (".h", ".c", ".inc")) + [os.path.join(p, "items", "items.cpp")] + below(os.path.join(p, "behaviour"), ("flags.txt",))


def luacheck(tools=TOOLS):
    """What tools/luacheck/build.cmd compiles."""
    return below(os.path.join(tools, "luacheck")) + below(os.path.join(tools, "hodproxy", "behaviour", "lua"))


def digest(files):
    """One hash of the files' names and bytes (line ends as LF: a checkout may turn them). A missing file counts as empty."""
    files = sorted({os.path.abspath(f) for f in files if os.path.isfile(f)})
    if not files:
        return ""
    stats = [os.stat(f) for f in files]
    key = tuple((f, s.st_size, s.st_mtime_ns) for f, s in zip(files, stats))
    if key not in _hashes:
        each = []   # (the name with its folder's, in the order of these names: the trees lie in different places)
        for f in files:
            with open(f, "rb") as fh:
                each.append("%s/%s %s\n" % (os.path.basename(os.path.dirname(f)), os.path.basename(f),
                                            hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()))
        _hashes[key] = hashlib.sha256("".join(sorted(each)).encode("utf-8")).hexdigest()
    return _hashes[key]


def _id(exe, want):
    s = os.stat(exe)
    return "%s %d %d" % (want, s.st_size, s.st_mtime_ns)


def state(exe, files):
    try:
        with open(exe + STAMP, encoding="ascii", errors="replace") as f:
            have = f.read().split()
        now = _id(exe, digest(files)).split()
    except OSError:
        return "unknown"
    if len(have) != 3 or have[1:] != now[1:]:
        return "unknown"
    return "own" if have[0] == now[0] else "other"


def foreign(exe, files):
    """For the tests that run `exe`: why it is not this tree's program, "" when it is. (Without the toolchain nothing can be
    built, and the program that is there is taken as it is.)"""
    s = state(exe, files)
    if s == "own" or not os.path.isdir(os.path.join(os.path.dirname(TOOLS), "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc")):
        return ""
    return "%s is not built from this tree's sources (%s)%s" % (os.path.basename(exe), s, ": " + SHARED if shared() else "")


@contextlib.contextmanager
def _alone(exe):
    """One build of a program at a time: the others wait and find it built. (The lock ends with its process.)"""
    if os.name != "nt":
        yield
        return
    import msvcrt
    with open(exe + ".lock", "a+b") as f:
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.5)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def build(exe, files, args, again=True, **kw):
    """Runs `args` (a build script's command line), which makes `exe`, and leaves the stamp. again=False: not when it is
    "own" by now. -> the script's output; BuildError when it failed."""
    if shared():
        raise BuildError(SHARED)
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    with _alone(exe):
        if not again and state(exe, files) == "own":
            return ""
        want = digest(files)
        if os.path.isfile(exe + STAMP):
            os.remove(exe + STAMP)
        # (a temp folder of its own: two trees that build at the same second would get one %RANDOM%)
        with tempfile.TemporaryDirectory(prefix="hod_helper_", ignore_cleanup_errors=True) as tmp:
            r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                               creationflags=_NO_WINDOW, env=dict(os.environ, TEMP=tmp, TMP=tmp), **kw)
        text = (r.stdout + r.stderr).strip()
        if r.returncode or not os.path.isfile(exe):
            raise BuildError(text[-400:] or "exit code %s" % r.returncode)
        if digest(files) == want:   # (the sources changed while it built: no stamp, so it is built again)
            with open(exe + STAMP, "w", encoding="ascii") as f:
                f.write(_id(exe, want) + "\n")
        return text


def ensure(exe, files, args, **kw):
    """Builds `exe` unless it is built from `files` already."""
    if state(exe, files) != "own":
        build(exe, files, args, again=False, **kw)
