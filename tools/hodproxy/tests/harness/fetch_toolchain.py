"""Fetches the one outside tool the engine-test harness needs and the repository does not carry: the LLVM/clang
toolchain in toolchain/clang+llvm-20.1.8-x86_64-pc-windows-msvc (clang, clang++, lld; also builds the tests'
wasm32 modules). Official release archive from github.com/llvm/llvm-project, size and sha256 pinned below
(the digest GitHub shows for that release asset). About 940 MB to download, about 2.5 GB unpacked.

  python -I tools/hodproxy/tests/harness/fetch_toolchain.py [--archive FILE]    (--archive: use an already
                                                                                downloaded .tar.xz, still checked)

Nothing is done when the folder already exists. The Visual Studio C++ build tools (tools/vsenv.cmd finds them) are
a second prerequisite: they supply the Windows headers and libraries; this script does not install them.
The Lua and wasm3 sources are not fetched: the patched copies the harness builds are tracked in
tools/hodproxy/behaviour/lua and tools/hodproxy/behaviour/wasm3 (with their licence files)."""
import hashlib, os, subprocess, sys, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
NAME = "clang+llvm-20.1.8-x86_64-pc-windows-msvc"
URL = "https://github.com/llvm/llvm-project/releases/download/llvmorg-20.1.8/clang%2Bllvm-20.1.8-x86_64-pc-windows-msvc.tar.xz"
SIZE = 939541912
SHA256 = "f229769f11d6a6edc8ada599c0cda964b7dee6ab1a08c6cf9dd7f513e85b107f"
DEST = os.path.join(ROOT, "toolchain")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    if os.path.isfile(os.path.join(DEST, NAME, "bin", "clang++.exe")):
        print("toolchain/%s is already there" % NAME)
        return 0
    arc = None
    if "--archive" in sys.argv:
        arc = sys.argv[sys.argv.index("--archive") + 1]
    else:
        os.makedirs(DEST, exist_ok=True)
        arc = os.path.join(DEST, NAME + ".tar.xz.part")
        print("downloading %s (%d MB) ..." % (URL, SIZE >> 20))
        urllib.request.urlretrieve(URL, arc)
    if os.path.getsize(arc) != SIZE or sha256(arc) != SHA256:
        print("%s: size or sha256 does not match the pinned release asset; not unpacked" % arc)
        return 1
    os.makedirs(DEST, exist_ok=True)
    print("unpacking into %s ..." % DEST)
    subprocess.check_call(["tar", "-xf", arc, "-C", DEST])   # (Windows' bsdtar reads .tar.xz)
    if arc.endswith(".part"):
        os.remove(arc)
    print("done: toolchain/%s" % NAME)
    return 0


if __name__ == "__main__":
    sys.exit(main())
