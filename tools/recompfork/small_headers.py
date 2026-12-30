"""Shows that the game's translated code compiles to the same machine code with the small headers (windows_kit) as with Microsoft's.

  py -3 -I tools/recompfork/small_headers.py --tree TREE [--jobs N] [--only REGEX] [--keep DIR]

A player's PC makes the game's program with Clang and windows_kit's headers only (docs/research/WINDOWS_BUILD_ON_PC_PLAN.md). TREE: a fork checkout
with a finished Windows build. Every translated file of it is compiled again the player's way, and each function is compared with the one in
the finished build: its bytes and everything it refers to. Run it after every change of the SDK's headers or of Clang."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coff   # noqa: E402

KIT = os.path.join(HERE, "windows_kit")
BUILD = os.path.join("out", "build", "win-amd64-release")
# What Microsoft's headers leave behind in an object though the game never uses it, and constants the compiler shares between files.
LEFT_BEHIND = re.compile(r"@std@@|^__xmm@|^__real@|simde|^\?\?_|_Avx2|_Fenv|RecompiledModule|local_stdio|^_?_?v?s?n?printf|scanf|^\?\?[01]")


def headers(clang_include, sdk_include):
    """The options that name the headers: the small ones first, then Clang's own and the SDK's."""
    return ["-nostdinc", "-I" + os.path.join(KIT, "std"), "-I" + KIT, "-isystem", sdk_include, "-isystem", clang_include]


def commands(tree):
    build = os.path.join(tree, BUILD)
    with open(os.path.join(build, "CMakeCache.txt"), encoding="utf-8") as f:
        ninja = re.search(r"^CMAKE_MAKE_PROGRAM\S*=(.+)$", f.read(), re.M)[1]
    return build, json.loads(subprocess.run([ninja, "-C", build, "-t", "compdb"], capture_output=True, text=True, check=True).stdout)


def generated(entry):
    path = entry["file"].replace("\\", "/")
    return "/generated/" in path and path.endswith(".cpp") and not path.endswith("/module_registry.cpp")


def small(command, out):
    """The build's own command for a file, with the small headers instead of the precompiled ones."""
    words = re.sub(r'(-Xclang )?-include(-pch)?( -Xclang)? ("[^"]*"|\S+)', " ", command)
    words = re.sub(r" -o \S+", "", re.sub(r" -M[DFT]( \S+)?", "", words))
    sdk = re.search(r'-isystem "([^"]*/include)"', words)
    clang = os.path.join(os.path.dirname(os.path.dirname(_long(words.split(" ", 1)[0]))), "lib", "clang")
    clang = os.path.join(clang, sorted(os.listdir(clang))[-1], "include")
    return words.replace(sdk[0], subprocess.list2cmdline(headers(clang, sdk[1]))) + " " + subprocess.list2cmdline(["-o", out])


def _long(path):
    return os.path.realpath(path)


def compare(build, entry, folder):
    """'' when the same, else what differs."""
    out = os.path.join(folder, re.sub(r"[\\/:]", "_", entry["output"]))
    r = subprocess.run(small(entry["command"], out), cwd=build, capture_output=True, text=True)
    if r.returncode:
        return "doesn't compile: " + "\n".join([line for line in r.stderr.splitlines() if "error" in line][:5]), 0
    ours, theirs = coff.content(out), coff.content(os.path.join(build, entry["output"]))
    names = {n for n in set(ours) | set(theirs) if not LEFT_BEHIND.search(n)}
    other = sorted(n for n in names if ours.get(n) != theirs.get(n))
    return "%d of %d differ: %s" % (len(other), len(names), ", ".join(other[:5])) if other else "", len(names)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tree", required=True)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--only", default="", help="only the files whose path has this")
    p.add_argument("--keep", help="the folder for the objects (else they go)")
    a = p.parse_args()
    build, entries = commands(os.path.abspath(a.tree))
    entries = [e for e in entries if generated(e) and re.search(a.only, e["file"].replace("\\", "/"))]
    if not entries:
        raise SystemExit("no translated file in %s" % build)
    with tempfile.TemporaryDirectory(prefix="small_headers_") as folder:
        if a.keep:
            folder = os.path.abspath(a.keep)
            os.makedirs(folder, exist_ok=True)
        began = time.monotonic()
        with ThreadPoolExecutor(a.jobs) as pool:
            said = list(pool.map(lambda e: compare(build, e, folder), entries))
    bad = [(e, s) for e, (s, _) in zip(entries, said) if s]
    for e, s in bad:
        print("%s: %s" % (e["file"], s))
    print("%d of %d files the same, %d functions and tables, %.0f s" % (len(entries) - len(bad), len(entries), sum(n for _, n in said), time.monotonic() - began))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
