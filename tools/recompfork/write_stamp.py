r"""Write openhod.json beside an OpenHoD build's exe (docs/research/RECOMP_FORK_PLAN.md §2.4, §4.3).

The Mod Loader and Play tell a fork install from an older build by this file. It records the fork's
version (version.txt of its source; before 1.0.0 recomps/hodfork/release.txt), the upstream tag it is based on, the fork commit, and the mod-host API version
(0 before phase F2; 1 since F2 added the mod host; 2 since F3 added the file layer, modules.txt, per-copy and heap
options: src/hod/host.h kApiVersion), from F3 the proxy marks the host serves, and "features": what the built tree
says it serves beyond its API version (src/hod/host.h kFeatures, read from --repo; e.g. "content-rows": redirect rows
into official DLC packages, fork 980fc11). A tree without kFeatures gets an empty list, so its build keeps the Mod
Loader's old refusals. "game_api": [oldest, newest], the game API versions the tree serves (src/hod/api/api.toml
oldest / newest; docs/research/OPENHOD_GAME_API.md §5); a tree without api.toml has no "game_api" key.
"platform": the OS and CPU the build is for (tools/hodlib/buildtarget.py PLATFORMS, e.g. "linux-x64"); the Mod Loader
refuses to install or start a build for another one. A stamp without it (before 2026-12-15) is windows-x64.
"module_runtime": {"file", "stamp"}, the SDK library that loads the modules and its build, as the runtime line of
hodmods/modules.txt names them (tools/hodlib/modulelib.py): for an install these tools can't read the library of, such
as a phone's. Left out when the library isn't beside the program or its build can't be read.

"commit_time": the fork commit's time (seconds), which tells two builds of one version apart. Beside the stamp goes
openhod-files.json: the size and SHA-256 of each program and library of the build, so the Mod Loader can tell a player's
download that lacks a file from a whole one (forkinstall.py check_build).

Before it writes anything it looks through the install's programs and libraries (leakcheck.py): one that names this PC's
user or the build's folders stops it, and the install is left without a stamp. A tree from before the fork's
cmake/map_source_paths.cmake always holds such names: it only gets a warning. --allow-names stamps any build, for tests
on this PC only (a debug build names its source folders on purpose).

usage: py -3 -I tools/recompfork/write_stamp.py INSTALL_DIR [--repo FORK_CHECKOUT] [--platform ID] [--program FILE]
                                                [--allow-names]

--platform is windows-x64 unless given. --program names the game program in INSTALL_DIR; it is needed only for a
platform whose program name isn't settled yet (Android, iOS).

--repo is the checkout the install was built from (a worktree such as recomps/hodfork/HarmonyRecomp-p4), so the
stamp's commit and dirty flag are that tree's; the default is the main checkout recomps/hodfork/HarmonyRecomp.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import leakcheck  # noqa: E402
from hodlib import buildtarget, modulelib, roomserver  # noqa: E402

FORK = os.path.join(ROOT, "recomps", "hodfork")
REPO = os.path.join(FORK, "HarmonyRecomp")
MOD_HOST_API = 2   # (the fork's src/hod/host.h kApiVersion; 2 since F3)
# The proxy marks the F3 host serves (the fork's src/hod/modules.h kMarks): the Mod Loader writes the clone-slot
# field and the 64-slot shot pool for these, as it does for a proxy that carries them.
MARKS = ["hodplayermodule dlltest12", "hodplayermodule dlltest12-15", "hodshotmodules 2", "hodshotmodules 3",
         "hodshotpool 64"]

MARKS_RE = re.compile(r"\bkMarks\s*\[\s*\]\s*=\s*\{([^}]*)\}")   # (src/hod/modules.h: a list of "mark" strings)


def marks(repo):
    """The tree's src/hod/modules.h kMarks (in order, no repeats); MARKS when the file or the list is missing (older trees)."""
    try:
        with open(os.path.join(repo, "src", "hod", "modules.h"), encoding="utf-8") as f:
            m = MARKS_RE.search(f.read())
    except OSError:
        return list(MARKS)
    if not m:
        return list(MARKS)
    out = []
    for name in re.findall(r'"([^"\\]*)"', m.group(1)):
        if name not in out:
            out.append(name)
    return out or list(MARKS)


FEATURE_RE = re.compile(r"\bkFeatures\s*\[\s*\]\s*=\s*\{([^}]*)\}")   # (src/hod/host.h: a list of "name" strings)
FEATURE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")


def features(repo):
    """The names in the tree's src/hod/host.h kFeatures (in order, no repeats); [] when the file or the list is missing.
    A name that isn't lower-case letters, digits and dashes stops the stamp: a stamp never says what the build doesn't."""
    path = os.path.join(repo, "src", "hod", "host.h")
    try:
        with open(path, encoding="utf-8") as f:
            m = FEATURE_RE.search(re.sub(r"//[^\n]*", "", f.read()))   # (a comment may hold a } or a "word")
    except OSError:
        return []
    if not m:
        return []
    out = []
    for name in re.findall(r'"([^"\\]*)"', m.group(1)):
        if not FEATURE_NAME_RE.match(name):
            sys.exit("bad feature name %r in %s" % (name, path))
        if name not in out:
            out.append(name)
    return out


SERVER_RE = re.compile(r'\bkRoomServer\s*\[\s*\]\s*=\s*"([^"\\]*)"\s*;')   # (src/online/room/server.h)


def check_room_server(repo, url=None):
    """The game and HoD Tools must ask the same server about room codes (hodlib/roomserver.py URL): else the stamp stops. A tree
    from before room codes has no such file."""
    url = roomserver.URL if url is None else url
    path = os.path.join(repo, "src", "online", "room", "server.h")
    try:
        with open(path, encoding="utf-8") as f:
            m = SERVER_RE.search(re.sub(r"(?m)^\s*//[^\n]*", "", f.read()))
    except FileNotFoundError:
        return
    if not m or m.group(1) != url:
        sys.exit("the room server's address in %s is not the one in hodlib/roomserver.py" % path)


PATH_ROW_RE = re.compile(r'(?:^\s*|\(|\{)\{?"([A-Za-z0-9_]{1,16})",', re.M)


def path_classes(repo):
    """The enemies a patrol path moves: the names of kClasses in the tree's src/hod/levelrules/paths_core.h; None when the
    file is missing. A list that can't be read stops the stamp."""
    path = os.path.join(repo, "src", "hod", "levelrules", "paths_core.h")
    try:
        with open(path, encoding="utf-8") as f:
            src = re.sub(r"//[^\n]*", "", f.read())
    except OSError:
        return None
    m = re.search(r"\bkClasses\s*\[\s*\]\s*=\s*\{(.*?)\n\};", src, re.S)
    names = PATH_ROW_RE.findall(m.group(1)) if m else []
    if len(names) < 2 or len(set(names)) != len(names):
        sys.exit("can't read the enemies of kClasses in %s" % path)
    return names


def game_api(repo):
    """[oldest, newest] from the tree's src/hod/api/api.toml; None when the file is missing. A file that doesn't hold
    two whole numbers 1 <= oldest <= newest stops the stamp."""
    path = os.path.join(repo, "src", "hod", "api", "api.toml")
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return None
    except (OSError, tomllib.TOMLDecodeError) as e:
        sys.exit("can't read %s: %s" % (path, e))
    lo, hi = data.get("oldest"), data.get("newest")
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (lo, hi)) or not 1 <= lo <= hi:
        sys.exit("bad oldest / newest in %s" % path)
    return [lo, hi]


def module_runtime(install, platform):
    """{"file", "stamp"} of the install's SDK library, or None."""
    path = os.path.join(install, modulelib.library_file("rexkernel", platform))
    try:
        return {"file": os.path.basename(path), "stamp": modulelib.stamp(path)}
    except (OSError, ValueError, struct.error):
        return None


STEAM = ("steam_api64.dll", "libsteam_api.so")   # (Valve's: a build may come without it, the Mod Loader puts its own there)
FILES = "openhod-files.json"   # (tools/modloader/forkinstall.py reads it)
BUILT = re.compile(r"\.(exe|dll|so(\.\d+)*|dylib|map|pdb)\Z", re.I)   # (what a build puts beside the program; the rest is the player's)


def write_files(install, program, exe_sha):
    """openhod-files.json: {"exe_sha256", "files": {name: [size, sha256]}} of the build's programs and libraries (not its .map
    and .pdb files, which a build given to players may leave out, nor Steam's library)."""
    files = {}
    for n in sorted(os.listdir(install)):
        p = os.path.join(install, n)
        if os.path.isfile(p) and (n == program or BUILT.search(n)) and not n.lower().endswith((".map", ".pdb")) and n not in STEAM:
            with open(p, "rb") as f:
                files[n] = [os.path.getsize(p), hashlib.file_digest(f, "sha256").hexdigest()]
    with open(os.path.join(install, FILES), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"exe_sha256": exe_sha, "files": files}, f, indent=1)
        f.write("\n")


def naming(install, program, repo):
    """The built files of the install that name this PC's user or the folders of the build."""
    built = [n for n in sorted(os.listdir(install)) if n == program or BUILT.search(n)]
    hits = leakcheck.scan([os.path.join(install, n) for n in built], (ROOT, repo))
    return [os.path.basename(p) for p in hits]


def maps_paths(repo):
    """Whether the tree is one whose build leaves the folders out."""
    return os.path.isfile(os.path.join(repo, "cmake", "map_source_paths.cmake"))


def git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True,
                          check=True).stdout.strip()


def version_of(repo):
    """OpenHoD's version as its source says it (version.txt), None for a tree from before there was one."""
    try:
        with open(os.path.join(repo, "version.txt"), encoding="utf-8") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None


def program_version(exe):
    """What a Windows program's properties say its version is, None without any. (FileVersion: ProductVersion names the SDK, too.)"""
    import pefile
    with pefile.PE(exe, fast_load=True) as pe:
        pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        for info in getattr(pe, "FileInfo", None) or []:
            for part in info:
                for table in getattr(part, "StringTable", None) or []:
                    if table.entries.get(b"FileVersion"):
                        return table.entries[b"FileVersion"].decode()
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("install")
    ap.add_argument("--repo", default=REPO, help="the fork checkout or worktree that was built")
    ap.add_argument("--fork", default=FORK, help=argparse.SUPPRESS)   # (release.txt's folder; tests only)
    ap.add_argument("--platform", default=buildtarget.DEFAULT, choices=list(buildtarget.PLATFORMS))
    ap.add_argument("--program", help="the game program's file name in the install folder")
    ap.add_argument("--allow-names", action="store_true", help="stamp a build that names this PC's user, for tests here")
    a = ap.parse_args(argv)
    repo = os.path.abspath(a.repo)
    if not os.path.isdir(repo):
        sys.exit("no fork checkout at %s" % repo)
    check_room_server(repo)
    install = os.path.abspath(a.install)
    program = a.program or buildtarget.program(a.platform)
    if program and version_of(repo) is None:   # (a tree from before the program was called OpenHoD)
        program = buildtarget.OLD_PROGRAMS.get(program, program)
    if not program:
        sys.exit("--platform %s needs --program: its game program has no settled name yet" % a.platform)
    exe = os.path.join(install, program)
    if not os.path.isfile(exe):
        sys.exit("no %s in %s" % (program, install))
    out = os.path.join(install, "openhod.json")
    named = naming(install, program, repo)
    if named:
        text = "%d of the build's files name this PC's user or folders: %s" % (
            len(named), ", ".join(named[:12]) + (", ..." if len(named) > 12 else ""))
        if maps_paths(repo) and not a.allow_names:
            if os.path.isfile(out):   # (an earlier build's: it says nothing about these files)
                os.remove(out)
            sys.exit("no stamp, " + text + "\nThe SDK package and gns-out must be built with map_source_paths too. "
                     "For a test on this PC only: --allow-names")
        print("WARNING: not to be shared, " + text)
    release = os.path.join(a.fork, "release.txt")
    version = version_of(repo) or (open(release, encoding="utf-8").read().strip() if os.path.isfile(release) else "dev")
    if a.platform.startswith("windows") and version_of(repo):   # (built before version.txt was changed: the window would name another)
        built = program_version(exe)
        if built != version:
            sys.exit("%s says it is version %s, version.txt says %s: build it again" % (program, built, version))
    with open(exe, "rb") as f:
        exe_sha = hashlib.sha256(f.read()).hexdigest()
    stamp = {
        "openhod": 1,
        "hodfork": 1,   # (the old name of the key: still read for one release)
        "version": version,
        "platform": a.platform,
        "upstream": git(repo, "describe", "--tags", "--abbrev=0", "refs/heads/upstream"),
        "commit": git(repo, "rev-parse", "HEAD"),
        "commit_time": int(git(repo, "show", "-s", "--format=%ct", "HEAD")),
        "dirty": bool(git(repo, "status", "--porcelain", "--untracked-files=no")),
        "mod_host_api": MOD_HOST_API,
        "marks": marks(repo),
        "features": features(repo),
        "exe_sha256": exe_sha,
    }
    api = game_api(repo)
    if api is not None:
        stamp["game_api"] = api
    paths = path_classes(repo)
    if paths is not None:
        stamp["path_classes"] = paths
    runtime = module_runtime(install, a.platform)
    if runtime:
        stamp["module_runtime"] = runtime
    write_files(install, program, exe_sha)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(stamp, f, indent=2)
        f.write("\n")
    print("wrote", out, json.dumps(stamp))
    return stamp


if __name__ == "__main__":
    main()
