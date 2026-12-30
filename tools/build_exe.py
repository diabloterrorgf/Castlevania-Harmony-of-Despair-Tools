"""Compile the level editor and the Mod Loader into one program, hodtools(.exe), with Nuitka.

  python tools/build_exe.py [--out work/exe] [--jobs N]

Nuitka turns the Python into C and builds it with this machine's compiler (Visual Studio's on Windows, gcc on
Linux); numpy, Pillow, pefile and Tk come along, so a player needs no Python. The program downloads nothing by itself:
what it can fetch (the level editor's SoundFonts for MIDI music, FFmpeg, Microsoft's XACT, Steamless, updates of mods) comes only
after the player asked for it. Those downloads use urllib over HTTPS: Nuitka follows urllib's import of ssl, so
_ssl.pyd and OpenSSL's libssl/libcrypto come along, and ssl.create_default_context() checks certificates against the
Windows certificate store (no certifi needed; checked 2026-11-14 with a program built with these options). Nuitka is
not allowed to download anything either: a missing compiler stops the build with a message.

The result is <out>/tools/: hodtools(.exe), its libraries and the two pages. make_package.py puts it into
"HoD Editor Files\\tools", where every path the tools use works as in this checkout (the library, projects and
loader data are found from there). The Windows build is also the one Proton/Wine runs on Linux. A native Linux build
is made the same way on a Linux machine (tools/recompfork/linux_build.sh package, then tools/make_linux_package.py),
without what only works on Windows: Game-sense, the HoD proxy, the mod test programs.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)

# Modules the program reaches by name (each command's script), beyond what Nuitka follows by itself.
# Game-sense (tools/hodsense, command "hodsense"): plain top-level modules that import each other by name. They are found
# through PYTHONPATH below; their data folder ships as files (DATA) and vgamepad (the pad daemon's ViGEm client) with its
# ViGEmClient.dll. hodsense.local.json (this PC's settings), shots/, runs/ and the item-name cache never ship.
HODSENSE_MODULES = ["hodsense", "ctrlmem", "winshot", "paddaemon", "softpad", "hs_act", "hs_hits", "hs_menu", "hs_multi", "hs_nav", "hs_run",
                    "hs_save", "hs_scene", "hs_setup", "hs_sound", "hs_status", "hs_stage", "hs_play", "hs_audio", "hs_ride", "hs_shots", "hs_pixels"]
HODSENSE_LOCAL = ("hodsense.local.json", "item_names.json", "selftest_overlay.png", ".last_menu_press")   # (+ shots/, runs/)
MODULES = ["start", "play_chapter", "extract_library", "extract_portraits", "extract_sprites", "extract_gimmick_sprites",
           "use_game", "import_music", "dev_unlock_lib", "dump_guest",
           "ds_sprite_info", "make_hodmods"] + HODSENSE_MODULES   # (ds_sprite_info, make_hodmods: the Mod Loader's Character
#                                                                   from a ROM, charhost/romchar.py)
PACKAGES = ["hodlib", "editor", "modloader", "charhost"]   # (charhost: character host templates and the host build,
#            imported by playerhost by name; its templates/ ship as files, below)
# Dana's ported mods' compiled module code (tools/nathanmodule, tools/cotmmodule: proxyrelease.DANA_PACKAGES) is never
# compiled in or shipped (user, 2026-12-01: no compiled Dana mods in a release). Nuitka is told not to follow them (the
# hodlib test modules import them), and the build's module list is checked (main(), and make_package.py again).
sys.path.insert(0, TOOLS)   # (python -I leaves the script's folder out)
from hodlib.proxyrelease import DANA_PACKAGES as LEFT_OUT  # noqa: E402
DATA = [("editor/static", "editor/static"), ("modloader/static", "modloader/static"), ("modloader/mods", "modloader/mods"),
        ("enemyai", "enemyai"),   # (the AI engine's sources: compiled into clone modules when they are built)
        ("hodlib/ai_originals", "hodlib/ai_originals"),   # (the official enemies' AI written down, read by aioriginals.py)
        ("hodlib/enemy_examples", "hodlib/enemy_examples"), ("hodlib/level_examples", "hodlib/level_examples"),   # (scriptwords.py)
        ("hodlib/ai_placement", "hodlib/ai_placement"),   # (the base-game AI placement settings, enemyai.placement_table)
        ("hodlib/fsb5", "hodlib/fsb5"),   # (FMOD's Vorbis setup headers, python-fsb5's MIT table: fsb5vorbis.py)
        ("hodlib/rom_art", "hodlib/rom_art"),   # (the canned ROM recipes' tables, resrecipes.canned: built-in mods' art;
        #                                        its *.png are generated test art, left out below)
        ("charhost/templates", "charhost/templates"),   # (character host templates, read by charhost/template.py)
        ("charhost/moves", "charhost/moves"),   # (Build a character's scripted move library, charhost/movelib.py; its
        #                                        offline/ test bench is left out below)
        ("hodlib/rom_enemies", "hodlib/rom_enemies"),   # (the Enemy Maker's "From a ROM..." enemy tables, enemymaker.py)
        ("hodlib/enemy_import", "hodlib/enemy_import"),   # (Enemy Import's behaviours and where their numbers stand, enemyimport.py)
        ("hodsense/data", "hodsense/data"),   # (Game-sense's learned menus and reach: tracked files only, NO_DATA)
        ("hodlib/templates", "hodlib/templates"),   # (hodtools new: the mod skeletons, hodlib/modnew.py; _common/luarc.json
        #                                           is written out as .luarc.json)
        ("hodlib/luals", "hodlib/luals"),   # (hod.* editor autocomplete, made by hodlib/luals_gen.py; copied into new mods)
        ("enemyhost", "enemyhost")]   # (the enemy module template catalogue, read by hodlib/behaviourmod.py: spec v0.30)
DATA_FILES = [("hodlib/game_sound_marks.txt", "hodlib/game_sound_marks.txt"),   # (single data files: soundnames.MARKS_FILE,
              ("hodlib/charviewer_states.json", "hodlib/charviewer_states.json"),   # charviewer.STATES_FILE,
              ("charhost/romchar_roles.json", "charhost/romchar_roles.json"),   # romchar.ROLES_FILE,
              ("hodlib/hod_names.json", "hodlib/hod_names.json"),   # luanames.NAMES_FILE (the hod.* typo check),
              ("hodlib/game_names.json", "hodlib/game_names.json"),   # gamenames.FILE (the game: names of mods),
              ("hodlib/enemy_calls.json", "hodlib/enemy_calls.json"),   # luaenemy.CALLS_FILE (a script enemy's calls),
              ("hodlib/things.lua", "hodlib/things.lua"),   # things.SCRIPT (a level's own things),
              ("hodlib/game_pictures.json", "hodlib/game_pictures.json"),   # gamelinks.ORIGINALS (the game's stage pictures),
              ("hodlib/dlc_opds.json", "hodlib/dlc_opds.json"),   # dlccopies.OPDS (copies of DLC enemies),
              ("hodlib/ai_animations.json", "hodlib/ai_animations.json"),   # enemylua.ANIMS_FILE,
              ("hodlib/game_texts.json", "hodlib/game_texts.json"),   # gamenames.TEXT_FILE (their game:text/ names),
              ("hodlib/fsb5/vorbis_headers.bin", "hodlib/fsb5/vorbis_headers.bin"),
              ("hodsense/README.md", "hodsense/README.md"), ("hodsense/KITS.md", "hodsense/KITS.md"),
              ("hodsense/KIT_GUIDE.md", "hodsense/KIT_GUIDE.md")]   # fsb5vorbis.TABLE_FILE: a
#   .bin, which Nuitka's --include-data-dir leaves out by itself, so it is named here)
NO_DATA = ["editor/static/tests/*", "hodlib/rom_art/*.png", "charhost/moves/offline/*"] + [
    "hodsense/data/" + f for f in ("item_names.json", "selftest_overlay.png", ".last_menu_press")] + [
    "hodsense/data/shots/*"]   # (this PC's own files in a DATA folder; data files of DATA folders that don't ship)
STAMP = "built_from.json"   # (next to hodtools.exe: the version and sources it was built from, checked by make_package.py)


def sources_hash():
    """One hash of everything compiled in: the tools' Python, the two pages and the built-in game mods (no tests/ or test/ folders)."""
    import hashlib
    h = hashlib.sha256()
    roots = [TOOLS] + [os.path.join(TOOLS, *src.split("/")) for src, _ in DATA] + [
        os.path.join(TOOLS, d) for d in ["hodproxy", "hodxex"]]   # (the native tools' sources: their builds in tools/bin
    # carry a link time, so the built files themselves would never match a hash taken before this script rebuilds them)
    files = set()
    for r in roots:
        for d, dirs, fs in os.walk(r):
            dirs[:] = [x for x in dirs if x not in ("__pycache__", "tests", "test", "loader_data")]
            if r == TOOLS and d == TOOLS:
                dirs[:] = [x for x in dirs if x in PACKAGES or x == "hodsense"]
            if r == TOOLS and os.path.basename(d) == "hodsense":
                dirs[:] = [x for x in dirs if x not in ("shots", "runs")]
            for f in fs:
                if os.path.basename(d) == "hodsense" or d.endswith(os.path.join("hodsense", "data")):
                    if f in HODSENSE_LOCAL:
                        continue
                if r != TOOLS or f.endswith(".py") or d != TOOLS:
                    files.add(os.path.join(d, f))
    for p in sorted(files):
        h.update(os.path.relpath(p, TOOLS).replace(os.sep, "/").encode() + b"\0")
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


PROXY_STAMP = "dxgi.dll.sources"   # (next to tools/bin/hodproxy/dxgi.dll: the hash of the sources it was built from)


def proxy_sources_hash():
    """One hash of what tools/hodproxy/build.cmd compiles: every file of tools/hodproxy (but caches), the AI headers
    hodproxy.cpp includes from tools/enemyai, and tools/vsenv.cmd (names and bytes)."""
    import hashlib
    h = hashlib.sha256()
    files = []
    for d, dirs, fs in os.walk(os.path.join(TOOLS, "hodproxy")):   # (dirs sorted in place: a fixed walk order)
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        files += [os.path.join(d, f) for f in sorted(fs)]
    ai = os.path.join(TOOLS, "enemyai")
    files += [os.path.join(ai, f) for f in sorted(os.listdir(ai)) if f.endswith(".h")]
    files.append(os.path.join(TOOLS, "vsenv.cmd"))
    for p in files:
        h.update(os.path.relpath(p, TOOLS).replace(os.sep, "/").encode("utf-8") + b"\0")
        with open(p, "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest()


def build_proxy(rebuild):
    """tools/hodproxy/build.cmd, unless tools/bin/hodproxy/dxgi.dll was built from these very sources (a rebuild is
    never byte-identical, and each new dll needs its own boot check in the game: the tested one is kept)."""
    out = os.path.join(TOOLS, "bin", "hodproxy")
    dll, stamp = os.path.join(out, "dxgi.dll"), os.path.join(out, PROXY_STAMP)
    want = proxy_sources_hash()

    def dll_id():   # (the dll the stamp speaks of: a dll built by hand since then is not taken for it)
        st = os.stat(dll)
        return "%s %d %d" % (want, st.st_size, st.st_mtime_ns)

    from hodlib import proxyrelease   # (no mod-specific code in the release proxy: HOD_RETIRED_NATHAN, user 2026-12-01)
    if not rebuild and os.path.isfile(dll) and os.path.isfile(stamp):
        with open(stamp, encoding="ascii", errors="replace") as f:
            if f.read().strip() == dll_id():
                print("tools/bin/hodproxy/dxgi.dll is built from these sources: kept (--rebuild-proxy builds it again)",
                      flush=True)
                proxyrelease.check_file(dll)
                return
    if os.path.isfile(stamp):
        os.remove(stamp)   # (no stamp while it builds: a failed build leaves none)
    if subprocess.call(["cmd", "/c", os.path.join(TOOLS, "hodproxy", "build.cmd")], cwd=TOOLS, stdin=subprocess.DEVNULL):
        raise SystemExit("tools/hodproxy/build.cmd failed")
    proxyrelease.check_file(dll)
    if proxy_sources_hash() != want:   # (the sources changed while it built: no stamp, so the next run builds again)
        return
    with open(stamp, "w", encoding="ascii") as f:
        f.write(dll_id() + "\n")


WAMR_VERSION = "2.4.6"   # (the AOT runtime tools/hodproxy/build.cmd links: behaviour/wamr/vendor_wamr.py; aotcache.RUNTIME)
WAMR_OUT = os.path.join(TOOLS, "bin", "wamr")
WAMR_SRC = os.path.join(TOOLS, "hodproxy", "behaviour", "wamr")
LLVM_NOTICE = """wamrc.exe (WAMR {wamr}'s AOT compiler, in this folder) statically links LLVM 20.1.8 (https://llvm.org).
LLVM's own LICENSE.TXT (llvm-project tag llvmorg-20.1.8, kept in tools/hodproxy/behaviour/wamr/third_party) follows.

"""
LLVM_LICENSE = os.path.join(WAMR_SRC, "third_party", "LLVM-LICENSE.TXT")
WAMR_README = """The compiled WebAssembly tier (the Mod Loader runs these at each Start; hodlib/aotcache.py):
  hodwasmprep.exe  the HoD proxy's own WASM check and gas pass (this project's code, GPLv3)
  wamrc.exe        WAMR {wamr}'s AOT compiler (github.com/wasm-micro-runtime/wasm-micro-runtime), built with
                   LLVM 20.1.8: Apache License v2.0 with LLVM Exceptions (WAMR-LICENSE.txt, LLVM-LICENSE.txt){more}
The HoD proxy (bin/hodproxy/dxgi.dll) contains WAMR {wamr}'s AOT runtime (same license, WAMR-LICENSE.txt).
Deleting this folder only turns the compiled tier off: WebAssembly mods then run on wasm3, as before.
"""


def find_wamrc(given=None):
    """wamrc.exe for tools/bin/wamr: --wamrc, else work/wamr_build_2.4.6 (tools/hodproxy/behaviour/wamr/build_wamrc.cmd)
    of this checkout or, from a release worktree, of the main checkout it belongs to."""
    if given:
        return given
    roots = [ROOT]
    try:   # (a worktree's common git folder is the main checkout's .git)
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT,
                                capture_output=True, text=True, timeout=30).stdout.strip()
        if common:
            roots.append(os.path.dirname(common))
    except (OSError, subprocess.SubprocessError):
        pass
    for r in roots:
        p = os.path.join(r, "work", "wamr_build_" + WAMR_VERSION, "wamrc.exe")
        if os.path.isfile(p):
            return p
    return None


def build_wamr_tools(wamrc=None):
    """tools/bin/wamr (WASM_LOADTIME_COMPILE.md C3, shipped from 2026-12-01): hodwasmprep.exe built fresh from
    tools/hodproxy/behaviour/wamr/hodwasmprep.cpp, wamrc.exe copied from its build (checked: the version the proxy's
    runtime is, nothing naming this PC's folders), and the license notices. A release must have them: a missing or
    wrong wamrc stops the build (python tools/build_exe.py --wamrc <path> names another one)."""
    import leakcheck
    src = find_wamrc(wamrc)
    if not src or not os.path.isfile(src):
        raise SystemExit("wamrc.exe not found (work/wamr_build_%s/wamrc.exe): build it with "
                         "tools/hodproxy/behaviour/wamr/build_wamrc.cmd, or pass --wamrc <path>" % WAMR_VERSION)
    try:
        ver = subprocess.run([src, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        raise SystemExit("%s does not run: %s" % (src, e))
    if ver.split()[-1:] != [WAMR_VERSION]:
        raise SystemExit("%s is %r, the proxy's AOT runtime is WAMR %s: build the matching wamrc" % (src, ver, WAMR_VERSION))
    if leakcheck.scan([src]):
        raise SystemExit("%s names this PC's user folder (a build without trimmed __FILE__): build it again with "
                         "tools/hodproxy/behaviour/wamr/build_wamrc.cmd" % src)
    if os.path.isdir(WAMR_OUT):
        shutil.rmtree(WAMR_OUT)
    os.makedirs(WAMR_OUT)
    llvm = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
    prep = os.path.join(WAMR_OUT, "hodwasmprep.exe")
    if subprocess.call(["cmd", "/c", "call", os.path.join(TOOLS, "vsenv.cmd"), ">nul", "2>nul", "&&", llvm, "-O2",
                        "-std=c++20", "-fuse-ld=lld", "-D_CRT_SECURE_NO_WARNINGS", os.path.join(WAMR_SRC, "hodwasmprep.cpp"),
                        "-o", prep], cwd=TOOLS, stdin=subprocess.DEVNULL):
        raise SystemExit("hodwasmprep.exe failed to build")
    for f in ("hodwasmprep.lib", "hodwasmprep.exp", "hodwasmprep.pdb"):
        if os.path.isfile(os.path.join(WAMR_OUT, f)):
            os.remove(os.path.join(WAMR_OUT, f))
    shutil.copy2(src, os.path.join(WAMR_OUT, "wamrc.exe"))
    lic = os.path.join(WAMR_SRC, "src", "LICENSE")
    with open(lic, encoding="utf-8") as f:
        wamr_license = f.read()
    with open(os.path.join(WAMR_OUT, "WAMR-LICENSE.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(wamr_license)
    with open(os.path.join(WAMR_OUT, "LLVM-LICENSE.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        with open(LLVM_LICENSE, encoding="utf-8") as g:
            f.write(LLVM_NOTICE.format(wamr=WAMR_VERSION) + g.read())
    more = ""   # (on Windows WAMR's runtime part of wamrc compiles zydis/zycore, MIT: their notices when the build has them)
    deps = os.path.join(os.path.dirname(src), "_deps")
    for name in ("zydis", "zycore"):
        p = os.path.join(deps, name + "-src", "LICENSE")
        if os.path.isfile(p):
            shutil.copy2(p, os.path.join(WAMR_OUT, "%s-LICENSE.txt" % name))
            more += ", %s (MIT: %s-LICENSE.txt)" % (name, name)
    if more:
        more = "\n                   and parts of" + more[1:]
    with open(os.path.join(WAMR_OUT, "README.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(WAMR_README.format(wamr=WAMR_VERSION, more=more))
    if leakcheck.scan([WAMR_OUT]):
        raise SystemExit("tools/bin/wamr names this PC's user folder: %s" % ", ".join(leakcheck.scan([WAMR_OUT])))
    print("tools/bin/wamr: %s, hodwasmprep.exe, notices (%.1f MB)" % (ver, sum(
        os.path.getsize(os.path.join(WAMR_OUT, f)) for f in os.listdir(WAMR_OUT)) / 1e6), flush=True)


REPORT = "compilation-report.xml"   # (Nuitka's report of the build: its module list goes into STAMP)


def vgamepad_version():
    from importlib import metadata
    return metadata.version("vgamepad")


def compiled_modules(report):
    """The names of the Python modules Nuitka put into the program, from its --report XML."""
    import xml.etree.ElementTree as ET
    try:
        names = sorted({m.get("name") for m in ET.parse(report).getroot().iter("module") if m.get("name")})
    except (OSError, ET.ParseError) as e:
        raise SystemExit("Nuitka's report %s can't be read: %s" % (report, e))
    if not names:
        raise SystemExit("Nuitka's report %s lists no modules" % report)
    return names


def build_helpers(a):
    """Windows' native helper programs into tools/bin (a: main's arguments)."""
    # Native helpers (Nuitka leaves exe/dll files out of data dirs): the XEX unpacker and the HoD proxy for cloned
    # enemies (hodlib/enemyclone.py, hodlib/enemyproxy.py look for them in tools/bin), built fresh from their sources.
    if subprocess.call(["cmd", "/c", os.path.join(TOOLS, "hodxex", "build.cmd")], cwd=TOOLS, stdin=subprocess.DEVNULL):
        raise SystemExit("tools/hodxex/build.cmd failed")
    build_proxy(a.rebuild_proxy)
    build_wamr_tools(a.wamrc)   # (the compiled WASM tier's tools: tools/bin/wamr, next to the proxy that loads their .aot)
    from hodlib import helperprog, modtest
    try:   # (each with the hash of its sources beside it)
        helperprog.build(os.path.join(TOOLS, "bin", "luacheck", "hodluac.exe"), helperprog.luacheck(),
                         ["cmd", "/c", os.path.join(TOOLS, "luacheck", "build.cmd")], cwd=TOOLS)
    except helperprog.BuildError as e:
        raise SystemExit("tools/luacheck/build.cmd failed: %s" % e)   # (tools/bin/luacheck/hodluac.exe: the Lua check at Add)
    try:
        helperprog.build(modtest.RUNNER, modtest.sources(1), ["cmd", "/c", modtest.BUILD], cwd=TOOLS)
    except helperprog.BuildError as e:
        raise SystemExit("tools/hodmodtest/build.cmd failed: %s" % e)   # (tools/bin/hodmodtest/hodmod_test.exe: hodtools test)
    # hodmod_test2.exe: hodtools test for behaviour API 2, from the OpenHoD checkout
    if not os.path.isdir(os.path.join(modtest.FORK_TREE, "src", "hod", "behaviour")):   # (no checkout: api 1 only)
        print("warning: no OpenHoD checkout at %s: the release has no hodmod_test2.exe (hodtools test for behaviour"
              " API 2)" % modtest.FORK_TREE)
        if os.path.isfile(modtest.RUNNER2):   # (an older one from another day: not shipped as if current)
            os.remove(modtest.RUNNER2)
    else:
        try:
            helperprog.build(modtest.RUNNER2, modtest.sources(2),
                             ["cmd", "/c", "call", modtest.BUILD, os.path.dirname(modtest.RUNNER2), modtest.FORK_TREE], cwd=TOOLS)
        except helperprog.BuildError as e:
            raise SystemExit("tools/hodmodtest/build.cmd with OpenHoD's engine (%s) failed: %s" % (modtest.FORK_TREE, e))
    from hodlib import enemyrun   # (hodenemy_run.exe: a script enemy's preview, with the engine OpenHoD is built from)
    if not os.path.isdir(os.path.join(enemyrun.FORK_TREE, "src", "hod", "behaviour")):
        print("warning: no OpenHoD checkout at %s: the release has no hodenemy_run.exe (the preview of enemies' Lua scripts)" % enemyrun.FORK_TREE)
        if os.path.isfile(enemyrun.EXE):
            os.remove(enemyrun.EXE)
    else:
        try:
            helperprog.build(enemyrun.EXE, enemyrun.sources(enemyrun.FORK_TREE),
                             ["cmd", "/c", "call", enemyrun.BUILD, enemyrun.FORK_TREE, os.path.dirname(enemyrun.EXE)], cwd=TOOLS)
        except helperprog.BuildError as e:
            raise SystemExit("tools/enemyrun/build.cmd with OpenHoD's headers (%s) failed: %s" % (enemyrun.FORK_TREE, e))


def capstone_library():
    """(capstone's native library, its file name in capstone/lib): Nuitka leaves it behind; capstone looks for it there."""
    import capstone
    here = os.path.join(os.path.dirname(capstone.__file__), "lib")
    if os.name == "nt":
        return os.path.join(here, "capstone.dll"), "capstone.dll"
    import glob   # (a pip package brings its own; Ubuntu's package uses the system's)
    for pattern in (os.path.join(here, "libcapstone.so*"), "/usr/lib/*/libcapstone.so.[0-9]*"):
        found = sorted(glob.glob(pattern))
        if found:
            return os.path.realpath(found[0]), os.path.basename(found[0])
    raise SystemExit("capstone's library was not found (apt package python3-capstone)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "work", "exe"))
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--allow-downloads", action="store_true",
                    help="let Nuitka fetch what it needs into its own cache (on Windows: Dependency Walker, once)")
    ap.add_argument("--rebuild-proxy", action="store_true",
                    help="build tools/bin/hodproxy/dxgi.dll again even when it was built from the same sources")
    ap.add_argument("--wamrc", help="the wamrc.exe to ship in tools/bin/wamr (default: work/wamr_build_%s/wamrc.exe, "
                    "built by tools/hodproxy/behaviour/wamr/build_wamrc.cmd)" % WAMR_VERSION)
    a = ap.parse_args()
    windows = os.name == "nt"
    if windows and (not find_wamrc(a.wamrc) or not os.path.isfile(find_wamrc(a.wamrc))):   # (before the long compile; checked fully later)
        raise SystemExit("wamrc.exe not found (work/wamr_build_%s/wamrc.exe): build it with "
                         "tools/hodproxy/behaviour/wamr/build_wamrc.cmd, or pass --wamrc <path>" % WAMR_VERSION)
    build = os.path.join(a.out, "build")
    os.makedirs(build, exist_ok=True)
    cmd = [sys.executable, "-m", "nuitka", "--standalone", "--output-dir=" + build, "--output-filename=hodtools",
           "--jobs=%d" % a.jobs, "--nofollow-import-to=tkinter", "--report=" + os.path.join(build, REPORT),
           "--nofollow-import-to=*.tests", "--python-flag=no_site"] + ["--noinclude-data-files=" + p for p in NO_DATA] + [
           "--nofollow-import-to=" + p for p in LEFT_OUT]   # (hodlib.scratch, enemies made from scratch: shipped since 0.3.0)
    from hodlib.version import NAME, NUMERIC, VERSION
    if os.name == "nt":
        cmd += ["--msvc=latest", "--windows-console-mode=force", "--company-name=HoD Map Editor",
                "--product-name=" + NAME, "--file-version=" + NUMERIC, "--product-version=" + NUMERIC,
                "--file-description=%s %s" % (NAME, VERSION)]
    if a.allow_downloads:
        cmd.append("--assume-yes-for-downloads")
    for p in PACKAGES:
        cmd.append("--include-package=" + p)
    # capstone (and its capstone.dll in capstone/lib): enemies made from scratch check their compiled code with it
    # (hodlib/scratch/ppcasm.check_subset imports it inside a function, which Nuitka does not follow by itself)
    cmd.append("--include-package=capstone")
    if windows:
        import vgamepad   # (Game-sense's pad daemon: the ViGEm client and its x64 library, which Nuitka leaves behind)
        vg_dir = os.path.dirname(vgamepad.__file__)
        # (never the ViGEmBus driver installers in vgamepad/win/vigem/install: players install the driver themselves)
        cmd += ["--include-package=vgamepad", "--noinclude-data-files=vgamepad/win/vigem/install/*", "--include-data-files=%s=vgamepad/win/vigem/client/x64/ViGEmClient.dll" %
                os.path.join(vg_dir, "win", "vigem", "client", "x64", "ViGEmClient.dll"),
                "--include-data-files=%s=hodsense/vgamepad-LICENSE.txt" % os.path.join(
                    os.path.dirname(vg_dir), "vgamepad-%s.dist-info" % vgamepad_version(), "licenses", "LICENSE")]
    cmd.append("--include-data-files=%s=capstone/lib/%s" % capstone_library())
    for m in MODULES:
        if windows or m not in HODSENSE_MODULES:
            cmd.append("--include-module=" + m)
    for src, dst in DATA:
        if (windows or not src.startswith("hodsense/")) and os.path.isdir(os.path.join(TOOLS, *src.split("/"))):
            cmd.append("--include-data-dir=%s=%s" % (os.path.join(TOOLS, *src.split("/")), dst))
    for src, dst in DATA_FILES:
        if windows or not src.startswith("hodsense/"):
            cmd.append("--include-data-files=%s=%s" % (os.path.join(TOOLS, *src.split("/")), dst))
    if not windows:   # (Game-sense drives the Windows game; hodtools.py says so)
        cmd += ["--nofollow-import-to=" + m for m in HODSENSE_MODULES]
    cmd.append(os.path.join(TOOLS, "hodtools.py"))
    print(" ".join('"%s"' % c if " " in c else c for c in cmd), flush=True)
    from hodlib import resrecipes
    stamp = {"version": VERSION, "sources": sources_hash()}   # (before compiling: what goes in is what is stamped)
    code_hash = resrecipes.source_code_hash()[0]   # (the converters' cache key: the compiled program has no .py)
    t0 = time.time()
    # (no "yes" to download prompts: stdin is closed, so a download Nuitka would want stops the build instead)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        ([os.path.join(TOOLS, "hodsense")] if windows else []) + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])))
    r = subprocess.call(cmd, cwd=TOOLS, stdin=subprocess.DEVNULL, env=env)   # (PYTHONPATH: Game-sense's modules)
    if r:
        raise SystemExit("Nuitka failed (exit %d)" % r)
    stamp["modules"] = compiled_modules(os.path.join(build, REPORT))
    from hodlib import proxyrelease
    bad = proxyrelease.dana_modules(stamp["modules"])
    if bad:   # (the user's rule: no compiled Dana mods in a release)
        raise SystemExit("the program has Dana's ported module code compiled in (%s): it must be left out (LEFT_OUT)"
                         % ", ".join(bad))
    dist = os.path.join(build, "hodtools.dist")
    drivers = [os.path.join(d, f) for d, _, fs in os.walk(dist) for f in fs if f.lower().endswith(".msi")]
    if drivers:   # (the package never carries or runs the ViGEmBus driver installer: user, 2026-12-06)
        raise SystemExit("the program carries a driver installer: %s" % ", ".join(drivers))
    out = os.path.join(a.out, "tools")
    if os.path.isdir(out):
        shutil.rmtree(out)
    shutil.move(dist, out)
    if windows:
        build_helpers(a)
    elif subprocess.call(["bash", os.path.join(TOOLS, "build_linux_helpers.sh")], cwd=TOOLS, stdin=subprocess.DEVNULL):
        raise SystemExit("tools/build_linux_helpers.sh failed")
    shutil.copytree(os.path.join(TOOLS, "bin"), os.path.join(out, "bin"), ignore=shutil.ignore_patterns("*.sources", "*.lock", "hsrec"))   # (hsrec: Game-sense's recorder, ours)
    with open(os.path.join(out, STAMP), "w") as f:
        json.dump(stamp, f)
    with open(os.path.join(out, resrecipes.CODE_HASH_FILE), "w") as f:   # (shipped: resrecipes.code_hash reads it)
        f.write(code_hash)
    exe = os.path.join(out, "hodtools.exe" if os.name == "nt" else "hodtools")
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("built %s (%.0f MB in all) in %.0f s" % (exe, size / 1e6, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
