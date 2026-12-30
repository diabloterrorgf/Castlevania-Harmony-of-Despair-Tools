"""Stands in for clang-cl in a run of run_parts.py: compiles each source once and keeps the object.

  cxx_cache.py CLANG_CL ARGS...      (the ARGS of a clang-cl call: /c, or sources and objects linked with /Fe)

An object is taken from the cache only when everything that decided it is the same: the compiler (path, size, time), every
flag, the include folders, the content of the source and of every file it included (files outside the checkout, the SDK's
and the compiler's: path, size, time and change time, so another SDK build never matches), and no file of the same name as an included
one came or went in the checkout or the include folders (it could be found first now). The link is never cached.
Paths in the checkout are kept relative to it, so worktrees share objects; an object that holds the checkout's own path
(__FILE__) belongs to that checkout alone. Anything unusual goes to clang-cl unchanged.

HOD_TESTS_CACHE: the folder (none: no cache, every source is compiled). HOD_TESTS_REPO: the checkout. HOD_TESTS_NAMES:
the list of its files by name, written once per run by run_parts.py (none: no cache).
"""
import ctypes
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

VERSION = 4
NOTE = b"Note: including file:"
SOURCES = (".c", ".cpp", ".cc", ".cxx")
OBJECTS = (".obj", ".lib", ".res", ".o")
SKIP = (".obj", ".pyc", ".dll", ".exe", ".pdb")     # no source includes these


class Unusual(Exception):
    pass


def split(args):
    """-> dict(flags, dirs, sources, inputs (objects and libraries, sources' places as None), fo, fe, compile_only, link)"""
    r = {"flags": [], "dirs": [], "inputs": [], "fo": None, "fe": None, "compile_only": False, "link": []}
    i = 0
    while i < len(args):
        a = args[i]
        low = a.lower()
        if low in ("/link", "-link"):
            r["link"] = args[i:]
            break
        if a in ("/I", "-I", "/imsvc", "-imsvc"):
            if i + 1 >= len(args):
                raise Unusual("no folder after " + a)
            r["dirs"] += [a, args[i + 1]]
            i += 2
            continue
        if a[:2] in ("/I", "-I"):
            r["dirs"].append(a)
        elif a[:3] in ("/Fo", "-Fo"):
            r["fo"] = a[3:]
        elif a[:3] in ("/Fe", "-Fe"):
            r["fe"] = a
        elif a in ("/c", "-c"):
            r["compile_only"] = True
        elif low.endswith(SOURCES + OBJECTS) and (a[:1] not in "/-" or os.path.exists(a)):
            names = sorted(glob.glob(a)) if "*" in a or "?" in a else [a]
            if not names:
                raise Unusual("nothing matches " + a)
            r["inputs"] += names
        elif a[:1] in "/-":
            if a[:3] in ("/Fd", "/Fp", "/Fa", "/FA", "/Fi", "/Fm", "/Yu", "/Yc", "/Tp", "/Tc", "/TP", "/TC", "/Zi", "/ZI") or a in (
                    "/E", "/EP", "/P", "/D", "/U", "/FI", "-o", "/o", "-Xclang", "-include", "/GL"):
                raise Unusual(a)
            r["flags"].append(a)
        else:
            raise Unusual(a)
        i += 1
    if not r["fo"] or r["fo"][-1:] not in "\\/":
        raise Unusual("/Fo is no folder")
    return r


def norm(path):
    return os.path.normcase(os.path.abspath(path))


class Places:
    """Paths written so that another checkout or part folder has the same ones."""
    def __init__(self, repo, out):
        self.roots = [(norm(p) + "\\", tag) for p, tag in ((out, "<out>\\"), (repo, "<repo>\\")) if p]

    def short(self, path):
        path = norm(path)
        for root, tag in self.roots:
            if path.startswith(root):
                return tag + path[len(root):]
        return path

    def full(self, short):
        for root, tag in self.roots:
            if short.startswith(tag):
                return root + short[len(tag):]
        return short


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = ctypes.c_void_p
_k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
_k32.GetFileInformationByHandleEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]


def changed_ns(path):
    """When the file system last changed this file (Unix time). Not the modified time: a copy keeps the original's."""
    h = _k32.CreateFileW(path, 0x80, 7, None, 3, 0, None)     # FILE_READ_ATTRIBUTES, shared, an existing file
    if h in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.get_last_error(), path)
    try:
        info = (ctypes.c_int64 * 5)()       # FILE_BASIC_INFO: created, read, written, changed, attributes
        if not _k32.GetFileInformationByHandleEx(h, 0, info, ctypes.sizeof(info)):
            raise OSError(ctypes.get_last_error(), path)
        return (info[3] - 116444736000000000) * 100
    finally:
        _k32.CloseHandle(h)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def state_of(short, places):
    """What a file is now: its content (in the checkout), or its size and times (outside)."""
    path = places.full(short)
    if short.startswith("<"):
        return sha(path)
    st = os.stat(path)
    return "%d %d %d" % (st.st_size, st.st_mtime_ns, changed_ns(path))


def same_names(shorts, names, places, out):
    """Every file that has the name of one of these, wherever an include could find it."""
    here = {n.lower() for n in os.listdir(out)} if out and os.path.isdir(out) else set()
    r = {}
    for n in sorted({os.path.basename(s) for s in shorts}):
        r[n] = sorted(names.get(n, []) + (["<out>\\" + n] if n in here else []))
    return r


def look(path):
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns, st.st_ino, changed_ns(path)


def record(folders):
    """What every file under these folders is now: path -> size, times, file id. (About 2,300 files, 0.1 to 0.2 s.)"""
    r = {}
    for folder in folders:
        for top, _, files in os.walk(folder):
            for n in files:
                if not n.lower().endswith(SKIP):
                    try:
                        r[norm(os.path.join(top, n))] = look(os.path.join(top, n))
                    except OSError:
                        pass     # (gone meanwhile, or held by its writer: a file without a record is a changed one)
    return r


def index(folders, places):
    """name -> the files called so under these folders (for HOD_TESTS_NAMES)"""
    r = {"*folders": [norm(f) for f in folders]}
    for folder in folders:
        for top, _, files in os.walk(folder):
            for n in files:
                if not n.lower().endswith(SKIP):
                    r.setdefault(n.lower(), []).append(places.short(os.path.join(top, n)))
    return r


def put(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def compile_one(compiler, r, source, obj, cache, repo, names):
    """-> (exit code, what the compiler said, kept)"""
    call = [compiler] + r["flags"] + r["dirs"] + ["/c", source, "/Fo" + obj]
    if not cache:
        done = subprocess.run(call, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout, False
    out = os.environ.get("OUT", "")
    places = Places(repo, out)
    st = os.stat(compiler)
    dirs = [d if d in ("/I", "-I", "/imsvc", "-imsvc") else
            d[:2] + places.short(d[2:]) if d[:2] in ("/I", "-I") else places.short(d) for d in r["dirs"]]
    what = [VERSION, norm(compiler), st.st_size, st.st_mtime_ns, r["flags"], dirs, places.short(source), sha(source)]
    what += [os.environ.get(v, "") for v in ("CL", "_CL_", "INCLUDE", "CPATH")]
    key = hashlib.sha256(json.dumps(what).encode()).hexdigest()
    base = os.path.join(cache, key[:2], key)
    try:
        with open(base + ".json", "rb") as f:
            known = json.load(f)
    except (OSError, ValueError):
        known = []
    for k in known:
        try:
            if k["repo"] in ("", norm(repo)) and all(state_of(s, places) == v for s, v in k["files"].items()) \
                    and same_names(k["files"], names, places, out) == k["names"]:
                with open(base + "." + k["obj"] + ".obj", "rb") as f:
                    data = f.read()
                if hashlib.sha256(data).hexdigest() != k["obj"]:
                    continue
                with open(obj, "wb") as f:
                    f.write(data)
                os.utime(base + "." + k["obj"] + ".obj")
                return 0, k["said"].encode("latin-1"), True
        except OSError:
            pass   # (a file of that time is gone, or the object was thrown out)
    # A file replaced while the compiler runs must not lend its new content to the old text's object. Its times don't tell:
    # a copy keeps both the modified and the change time of its original (2026-12-22). So every file is compared with its own
    # record from before; only files outside the listed folders (the compiler's and Windows' own) are judged by the clock.
    listed = [norm(f) + "\\" for f in names["*folders"] + [out] if f]
    before = record(names["*folders"] + ([out] if out else []))
    began = time.time_ns() - 100_000_000     # (the file system's clock ticks coarsely)
    same_source = sha(source) == what[7]
    done = subprocess.run(call[:1] + ["/showIncludes"] + call[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said, files = [], {source}
    for l in done.stdout.splitlines(True):
        if l.startswith(NOTE):
            files.add(l[len(NOTE):].strip().decode("utf-8", "replace"))
        else:
            said.append(l)
    said = b"".join(said)
    if done.returncode:
        return done.returncode, said, False
    try:
        shorts = {places.short(f): None for f in files}
        for s in shorts:
            shorts[s] = state_of(s, places)
        for f in map(norm, files):
            if f.startswith(tuple(listed)):
                same = before.get(f) == look(f)
            else:
                same = changed_ns(f) < began and os.stat(f).st_mtime_ns < began
            if not (same and same_source):
                return 0, said, False
        # the run's list of names is from its start: when a file of an included one's name came or went since, the list is
        # not what this compile saw (it could have hidden the one that was used)
        there = {}
        for f in before:
            there.setdefault(os.path.basename(f), set()).add(places.short(f))
        for n, listed_now in same_names(shorts, names, places, out).items():
            if set(listed_now) != there.get(n, set()):
                return 0, said, False
        with open(obj, "rb") as f:
            data = f.read()
        mine = any(has(data + said, p) for p in (repo, out) if p)
        one = {"repo": norm(repo) if mine else "", "files": shorts, "names": same_names(shorts, names, places, out),
               "obj": hashlib.sha256(data).hexdigest(), "said": said.decode("latin-1")}
        os.makedirs(os.path.dirname(base), exist_ok=True)
        put(base + "." + one["obj"] + ".obj", data)
        put(base + ".json", json.dumps([one] + [k for k in known if any(k[n] != one[n] for n in ("repo", "files", "names"))][:15]).encode())
    except OSError:
        pass   # (the cache is a help, never a reason to fail)
    return 0, said, False


def has(data, path):
    """Does this hold the path, as plain or wide text, with either slash?"""
    low = data.lower().replace(b"\\\\", b"/").replace(b"\\", b"/")
    path = os.path.abspath(path).replace("\\", "/").lower()
    return path.encode("utf-8") in low or path.encode("utf-16-le") in data.lower().replace(b"\\\0", b"/\0")


def main(argv):
    compiler, args = argv[0], argv[1:]
    try:
        r = split(args)
        sources = [n for n in r["inputs"] if n.lower().endswith(SOURCES)]
        objs = {s: os.path.join(r["fo"], os.path.splitext(os.path.basename(s))[0] + ".obj") for s in sources}
        if not sources or len(set(os.path.normcase(o) for o in objs.values())) != len(sources):
            raise Unusual("no source, or two of one name")
    except Unusual:
        return subprocess.run([compiler] + args).returncode
    cache, repo = os.environ.get("HOD_TESTS_CACHE", ""), os.environ.get("HOD_TESTS_REPO", "")
    names = {}
    try:
        with open(os.environ.get("HOD_TESTS_NAMES", ""), encoding="utf-8") as f:
            names = json.load(f)
        inside = [norm(p) + "\\" for p in names["*folders"] + [os.environ.get("OUT", "")] if p]
        folders = [d[2:] or r["dirs"][i + 1] for i, d in enumerate(r["dirs"]) if d[:2] in ("/I", "-I")]
        if any(d.startswith(("/imsvc", "-imsvc")) for d in r["dirs"]) or \
                not all(any((norm(d) + "\\").startswith(p) for p in inside) for d in folders):
            cache = ""   # (a folder whose files run_parts.py didn't list)
    except (OSError, ValueError, KeyError):
        cache = ""
    for s in sources:
        rc, said, kept = compile_one(compiler, r, s, objs[s], cache, repo, names)
        if os.environ.get("HOD_TESTS_COUNT"):
            fd, _ = tempfile.mkstemp(dir=os.environ["HOD_TESTS_COUNT"], prefix="kept" if kept else "compiled")
            os.close(fd)
        sys.stdout.buffer.write(said)
        sys.stdout.buffer.flush()
        if rc:
            return rc
    if r["compile_only"]:
        return 0
    return subprocess.run([compiler] + r["flags"] + [objs.get(n, n) for n in r["inputs"]] + ["/Fo" + r["fo"]]
                          + ([r["fe"]] if r["fe"] else []) + r["link"]).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
