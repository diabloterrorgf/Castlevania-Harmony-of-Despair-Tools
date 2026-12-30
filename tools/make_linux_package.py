"""Build the Linux package of HoD Tools: the Mod Loader, the Level Editor and the Enemy Maker for Linux (x64).

  python3 -I tools/build_exe.py            (first, on Linux: compiles the tools into work/exe/tools)
  python3 -I tools/make_linux_package.py [--exe work/exe/tools] [--out dist/linux]
                                           -> OUT/HoD Tools/ and OUT/HoD-Tools-<version>-linux-x64.tar.gz

tools/recompfork/linux_build.sh package does both. A player unpacks it anywhere and runs start-modloader.sh: nothing to
install, no Python needed. The tools open in the browser. Needs glibc of the system it was built on or newer (Ubuntu
24.04: 2.39; not tried on SteamOS). No game files, nothing that names this PC (leakcheck.py). It publishes
nothing. (T-tools-linux-package)
"""
import argparse
import json
import os
import re
import shutil
import stat
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
import build_exe  # noqa: E402
import make_package as mp  # noqa: E402
from hodlib import legaltexts, modulelib, proxyrelease  # noqa: E402
from hodlib.version import VERSION  # noqa: E402

FILES = "HoD Editor Files"
HELPERS = ("hodxex", "luacheck/hodluac", "wamr/hodwasmprep", "wamr/wamrc")   # (tools/build_linux_helpers.sh)
STEAM = "libsteam_api.so"
LAUNCHER = """#!/bin/sh
# {title}. Keep this running while you use it: closing it stops the {what} (not the game).
here=$(dirname "$(readlink -f "$0")")
exec "$here/HoD Editor Files/tools/hodtools" {arg} --ask-terms "$@"
"""
LAUNCHERS = (("start-modloader.sh", "HoD Mod Loader", "Mod Loader", "loader"),   # (its name: the game's F6 looks for it)
             ("start-editor.sh", "HoD Level Editor and Enemy Maker", "editor", "editor"))
README = """HoD Tools {version} for Linux (x64)
===================================

Unpack this folder anywhere you may write (your home folder, for example). There is nothing to install.

  ./start-modloader.sh   the Mod Loader: installs OpenHoD, installs chapters (.hodchapter), turns game mods (.hodmod) on
                         and off and starts the game
  ./start-editor.sh      the Level Editor and, at /enemies, the Enemy Maker

Each opens in your browser and runs until you close its terminal window. If no browser opens, open it yourself:
http://localhost:8780/ for the Mod Loader, http://localhost:8765/ for the editor.

On a Steam Deck: switch to desktop mode, open the folder, and choose "Execute" when the file manager asks what to do with
start-modloader.sh.

The editor builds its library from your own game files at its first start, which takes a few minutes. The file
dialogs are your desktop's own (kdialog or zenity); without them, type a path or drop the file on the page.
ffmpeg, if your system has it, lets the editor import mp3, ogg and flac music.

Not in the Linux tools: Game-sense, `hodtools test`, making music packs (Microsoft's XACT is Windows only) and play over the Steam
tunnel. Building the code of new enemies needs OpenHoD's sources.

Your levels are in "HoD Editor Files/projects". Updating: close the tools and unpack the new version over the old one;
never delete "HoD Editor Files", it holds your levels, drafts, settings and save backups.

GNU GPL version 3 or later (LICENSE.txt), the docs CC BY-SA 4.0 (LICENSE-docs.txt). An unofficial fan tool, not affiliated
with Konami; it contains no game files and works with your own copy of the game. NOTICE.txt and "HoD Editor Files/licenses" name
the parts other people made. TERMS.txt holds the Terms of Service: by using the tools you accept them. PRIVACY.txt says what the
programs store and send.
"""
NOTICES = (("numpy", "python3-numpy"), ("Pillow", "python3-pil"), ("pefile", "python3-pefile"), ("capstone", "python3-capstone"),
           ("Python", "libpython3.12-stdlib"))


def notices(dst, libraries):
    """The license texts of what is built in: Ubuntu's copyright files of the packages it came from, and of the system
    libraries Nuitka put beside the program."""
    import subprocess
    os.makedirs(dst, exist_ok=True)
    lack = []
    owners = {}
    for lib in libraries:   # (the package each library came from)
        r = subprocess.run(["dpkg-query", "-S", "*/" + lib], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            owners.setdefault(line.partition(":")[0], []).append(lib)
            break
        else:
            lack.append(lib)
    for name, package in NOTICES + tuple((p, p) for p in sorted(owners)):
        src = "/usr/share/doc/%s/copyright" % package
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(dst, name + "-LICENSE.txt"))
        else:
            lack.append(package)
    from importlib import metadata
    try:   # (Nuitka's runtime is in the program too; not Ubuntu's Nuitka: linux_build.sh nuitka)
        texts = [f for f in metadata.distribution("nuitka").files or [] if "licenses" in f.parts]
    except metadata.PackageNotFoundError:
        texts = []
    for f in texts:
        shutil.copyfile(f.locate(), os.path.join(dst, "Nuitka-" + f.name))
    common = set()   # (Ubuntu's files name the long licenses by their path there: those texts come along)
    for f in os.listdir(dst):
        with open(os.path.join(dst, f), encoding="utf-8", errors="replace") as h:
            common |= {n.rstrip(".") for n in re.findall(r"/usr/share/common-licenses/([\w.+-]+)", h.read())}
    for n in sorted(common):
        src = "/usr/share/common-licenses/" + n
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(dst, "common-license-%s.txt" % n))
        else:
            lack.append(src)
    return sorted(set(lack) | (set() if texts else {"nuitka"}))


def make(exe, out):
    """The package folder; raises SystemExit with the reason when something it needs isn't there."""
    program = os.path.join(exe, "hodtools")
    if not os.path.isfile(program) or not modulelib.is_elf(program):
        raise SystemExit("build the program first, on Linux: python3 -I tools/build_exe.py")
    try:
        with open(os.path.join(exe, build_exe.STAMP), encoding="utf-8") as f:
            built = json.load(f)
    except (OSError, ValueError):
        built = {}
    if built.get("version") != VERSION or built.get("sources") != build_exe.sources_hash():
        raise SystemExit("the compiled program is older than the tools: run tools/build_exe.py again")
    top = os.path.join(out, "HoD Tools")
    if os.path.isdir(top):
        shutil.rmtree(top)
    files = os.path.join(top, FILES)
    tools = os.path.join(files, "tools")
    mp.copy_tree(exe, tools, skip=("loader_data", build_exe.STAMP, "hodproxy", "hodmodtest"))
    lack = [h for h in HELPERS if not os.path.isfile(os.path.join(tools, "bin", *h.split("/")))]
    if lack:
        raise SystemExit("the package lacks tools/bin/%s (tools/build_linux_helpers.sh)" % ", ".join(lack))
    strangers = [f for _, _, fs in os.walk(tools) for f in fs if f.lower().endswith((".exe", ".dll", ".msi"))]
    if strangers:
        raise SystemExit("Windows programs in the Linux package: %s" % ", ".join(strangers[:8]))
    dana = proxyrelease.dana_files(tools, TOOLS) + proxyrelease.dana_modules(built.get("modules") or [])
    if dana or not built.get("modules"):
        raise SystemExit("the package has Dana's ported module code in it, or no module list: %s" % ", ".join(dana[:8]))
    lack = [p for p in mp.missing_tracked_data(ROOT, tools) if not p.startswith("hodsense/")] + mp.missing_build_inputs(TOOLS, tools)
    if lack:
        raise SystemExit("the package lacks these files: %s" % ", ".join(lack[:8]))
    steam = os.path.join(TOOLS, "modloader", "loader_data", "steam", STEAM)
    if os.path.isfile(steam):   # (Valve's redistributable, unchanged: the SDK agreement allows it; forkinstall.ship_steam)
        os.makedirs(os.path.join(tools, "modloader", "steam"), exist_ok=True)
        shutil.copyfile(steam, os.path.join(tools, "modloader", "steam", STEAM))
    else:
        print("note: no %s: the package can't place it beside OpenHoD (Steam online)" % STEAM)
    licenses = os.path.join(files, "licenses")
    mp.proxy_licenses(licenses)
    shutil.copyfile(build_exe.LLVM_LICENSE, os.path.join(licenses, "LLVM-LICENSE.txt"))
    shutil.copyfile(os.path.join(TOOLS, "hodlib", "fsb5", "LICENSE.txt"), os.path.join(licenses, "python-fsb5-LICENSE.txt"))
    libraries = sorted(f for f in os.listdir(tools) if ".so" in f and f.startswith("lib"))   # (the others: Python's own modules)
    lack = notices(licenses, libraries)
    if lack:
        raise SystemExit("no license text found for: %s" % ", ".join(lack))
    for d in ("projects", "tilesets", os.path.join("examples", "levels", "assets"), os.path.join("examples", "levels", "music"), os.path.join("docs", "research"),
              os.path.join("toolchain", "soundfonts")):
        os.makedirs(os.path.join(files, d))
    for f in mp.EXAMPLE_LEVELS:
        shutil.copyfile(os.path.join(ROOT, "examples", "levels", f), os.path.join(files, "examples", "levels", f))
    for f in mp.EXAMPLE_PICTURES:
        shutil.copyfile(os.path.join(ROOT, "examples", "levels", "assets", f), os.path.join(files, "examples", "levels", "assets", f))
    for f in mp.EXAMPLE_MUSIC:
        shutil.copyfile(os.path.join(ROOT, "examples", "levels", "music", f), os.path.join(files, "examples", "levels", "music", f))
    shutil.copyfile(os.path.join(ROOT, "docs", "research", "enemy_contract.json"),
                    os.path.join(files, "docs", "research", "enemy_contract.json"))
    for f in ("README.md", "demo_castle.mid"):
        shutil.copyfile(os.path.join(ROOT, "toolchain", "soundfonts", f), os.path.join(files, "toolchain", "soundfonts", f))
    for name, title, what, arg in LAUNCHERS:
        with open(os.path.join(top, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(LAUNCHER.format(title=title, what=what, arg=arg))
    with open(os.path.join(top, "README.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(README.replace("{version}", VERSION))
    legaltexts.copy(ROOT, top)
    shutil.copyfile(os.path.join(ROOT, "CHANGELOG.md"), os.path.join(top, "CHANGELOG.txt"))
    for f in ("HODMOD_REFERENCE_FOR_AI.md", "MARKUP_AND_BUILD.md") + mp.MOD_DOCS:
        os.makedirs(os.path.dirname(os.path.join(top, "docs", f)), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "docs", f), os.path.join(top, "docs", f))
    for d, _, fs in os.walk(top):   # (the same rights for everybody, whatever this PC's umask or file system says)
        os.chmod(d, 0o755)
        for f in fs:
            p = os.path.join(d, f)
            os.chmod(p, 0o755 if f.endswith(".sh") or modulelib.is_elf(p) else 0o644)
    import leakcheck
    own = [ROOT]
    m = re.match(r"/mnt/(\w)(/Users/[^/]+)", os.environ.get("HOD_WIN", ""))
    if m:   # (built in WSL: the Windows user's folder, by both its names)
        own += [m.group(0), m.group(1).upper() + ":" + m.group(2)]
    leaks = leakcheck.scan([top], own)
    if leaks:
        raise SystemExit("these packaged files name this PC's folders:\n  " + "\n  ".join(os.path.relpath(p, top) for p in leaks))
    import usernames
    named = usernames.scan([top])
    if named:
        raise SystemExit("these packaged files hold an account user name (usernames.py):\n  " + "\n  ".join(os.path.relpath(p, top) for p in named))
    return top


def pack(top, out):
    path = os.path.join(out, "HoD-Tools-%s-linux-x64.tar.gz" % VERSION)

    def plain(info):   # (nobody's user name in it)
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        return info
    with tarfile.open(path, "w:gz") as t:
        t.add(top, os.path.basename(top), filter=plain)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", default=os.path.join(ROOT, "work", "exe", "tools"))
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "linux"))
    a = ap.parse_args()
    if not sys.platform.startswith("linux"):
        raise SystemExit("the Linux package is built on Linux (tools/recompfork/linux_build.sh package)")
    top = make(os.path.abspath(a.exe), os.path.abspath(a.out))
    path = pack(top, os.path.abspath(a.out))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(top) for f in fs)
    print("package: %s (%.0f MB), %s (%.0f MB)" % (top, size / 1e6, path, os.stat(path)[stat.ST_SIZE] / 1e6))


if __name__ == "__main__":
    main()
