"""Build the drop-in package of the level editor and the mod loader.

  python tools/build_exe.py               (first: compiles the tools into work/exe/tools)
  python tools/make_package.py            -> dist/HoD Editor/ and dist/HoD-Editor-<version>.zip
  python tools/make_package.py --python   the older kind: a copy of this Python and the tools' scripts

Unzip it into the game's folder (where harmonyrecomp.exe is) and double-click a launcher: nothing to install.
The package holds one compiled program (hodtools.exe, with numpy, Pillow, pefile and capstone built in) and only this project's
tools; no game files. It also runs under Proton/Wine. The editor builds its library from the player's own game files
on first start.
"""
import fnmatch
import glob
import json
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
DIST = os.path.join(ROOT, "dist")
OUT = os.path.join(DIST, "HoD Editor")
FILES = os.path.join(OUT, "HoD Editor Files")
GUIDE = os.path.join(ROOT, "docs", "HoD Level Editor Guide.pdf")

# The tools a player needs (the rest of tools/ is for development: reverse engineering, test drivers, ...).
TOOL_FILES = ["start.py", "extract_library.py", "extract_portraits.py", "extract_sprites.py", "extract_gimmick_sprites.py", "import_music.py",
              "play_chapter.py", "dev_unlock_lib.py", "dump_guest.py"]   # (Play: straight into the stage)
TOOL_DIRS = {"hodlib": None, "editor": ("tests",), "modloader": ("loader_data",), "bin": None, "enemyai": None,   # (bin: hodxex, the HoD proxy; enemyai: the engine built into clone modules)
             "charhost": ("test_template.py", "test_build.py"),   # (character host templates and the host build: playerhost)
             "enemyhost": None,
             # (Game-sense, the "hodsense" command: this PC's settings (hodsense.local.json), its shots, runs and caches never ship)
             "hodsense": ("shots", "runs", "hodsense.local.json", "item_names.json", "selftest_overlay.png", ".last_menu_press")}   # (the enemy module template catalogue, read by hodlib/behaviourmod.py: spec v0.30)
# (Dana's ported mods' compiled module code, tools/nathanmodule and tools/cotmmodule, is never packaged: the user's rule,
# 2026-12-01; hodlib/proxyrelease.py DANA_PACKAGES, checked in main() for both kinds.)
# The C++ the player's PC compiles (clone building): every file of these folders must be in the package, in both kinds
# (missing_build_inputs; 0.5.0 shipped without the module src folders, so mods needing them could not be turned on).
BUILD_INPUTS = ("enemyai",)
# The git-tracked data files (not Python) of the shipped tools folders that don't ship (missing_tracked_data: every other
# one must be in the package, so a new data folder can't be left out of tools/build_exe.py DATA unnoticed, as 0.5.6's
# rom_art, ai_placement and game_sound_ids.txt nearly were). Patterns are relative to tools/.
DATA_SKIP = ("hodlib/rom_art/*.png",       # (generated test art: ooe_glyphs.refectio_generated makes it in code)
             "modloader/builtin/*",        # (make_hodmods.py's inputs: built into the .hodmod files of modloader/mods)
             "modloader/k7_golden.json",   # (test_k7_builtins.py's record of the compiled versions)
             "enemyai/*_test.cpp",         # (the AI engine's own tests)
             "charhost/moves/offline/*",   # (the move library's offline test bench: engine_test.cpp, lua_run.c)
             "hodsense/recorder/*")        # (Game-sense's video recorder source: `record` is refused in the compiled program)
MOD_DOCS = ("research/behaviour_api/BEHAVIOUR_API_SPEC.md", "research/ROM_ART_RECIPES.md",   # (docs\ beside the
            "research/CHARACTER_HOST_DESIGN.md", "research/ITEM_SLOTS_SPEC.md",              #  reference, at the
            "research/CHEST_POOLS.md", "HODSENSE_FOR_MOD_CREATORS.md", "HOD_AUTOCOMPLETE.md")                                                     #  paths it names them by)
EXAMPLE_LEVELS = ("Group Switch Example.json",)   # (examples/levels: examples/build_group_switch_example.py)
WAMR_FILES = ("hodwasmprep.exe", "wamrc.exe", "WAMR-LICENSE.txt", "LLVM-LICENSE.txt", "README.txt")   # (tools/bin/wamr)
PY_SKIP = {"test", "tests", "idlelib", "ensurepip", "turtledemo", "site-packages", "__pycache__", "venv", "lib2to3"}
SITE_PACKAGES = ("numpy", "numpy.libs", "PIL", "pillow.libs", "capstone",   # (capstone: enemies made from scratch)
                 "ordlookup")   # (pefile's: the Mod Loader reads the game's exe with pefile to turn code mods on)
SITE_MODULES = ("pefile.py", "peutils.py")   # (pefile is plain modules, not a package folder)

EXE_DIST = os.path.join(ROOT, "work", "exe", "tools")   # what tools/build_exe.py makes
HOST_EXE = os.path.join(ROOT, "work", "host", "HoD Tools.exe")   # what tools/build_host.py makes: the window with both tools
WEBVIEW2_LICENSE = os.path.join(ROOT, "toolchain", "webview2")   # (the SDK's LICENSE.txt: its loader is linked into the exe)
LAUNCHER_EXE = """@echo off
rem {title}: keep this window open while you use it (closing it stops the {what}).
title {title}
"%~dp0HoD Editor Files\\tools\\hodtools.exe" {arg} %*
if errorlevel 1 pause
"""
LAUNCHER = """@echo off
rem {title}: keep this window open while you use it (closing it stops the {what}).
title {title}
"%~dp0HoD Editor Files\\python\\python.exe" -I "%~dp0HoD Editor Files\\tools\\start.py" {arg} %*
if errorlevel 1 pause
"""

README = """HoD Level Editor and Mod Loader {version}
===================================

Install: put "HoD Tools.exe" and the "HoD Editor Files" folder in the game's folder, next to
harmonyrecomp.exe. Nothing else to install: no Python and no browser needed. The tools download only what you
ask for, after asking: SoundFonts for MIDI music, and for building cloned enemies in the Enemy Maker ("Set up clone
building…", Wrexxial's HarmonyRecomp) the build tools of the game's release from Wrexxial's GitHub (about 170 MB)
and, without Visual Studio, Microsoft's C++ components (300-500 MB, after you accept Microsoft's license).

  HoD Tools.exe            the Mod Loader, the level editor and the Enemy Maker, each in a tab of one window:
                             Mod Loader     install chapters made with the editor (.hodchapter files) and turn game
                                            mods (.hodmod files) on and off, then start the game with "Start the
                                            game": it puts the game mods in and checks your chapters loaded. Game
                                            mods work only when the game is started from there.
                             Level Editor   make and play your own chapters
                             Enemy Maker    make enemies of your own, usable in any level
                           It opens on the Mod Loader ("HoD Tools.exe editor" opens on the editor,
                           "HoD Tools.exe enemies" on the Enemy Maker). Closing the window stops the tools (not
                           the game). Keep it open while you play with game mods: the
                           Mod Loader puts them in at each stage start.

The tools find the game's files by themselves. The first start of the editor builds its library from
your game files (a few minutes). Start the game once before that, so its setup has imported your files.
Play and Install need at least one official DLC installed (any of them); without it you can still build and save
levels. Made for Wrexxial's HarmonyRecomp v0.6.0 (start it once first: it installs your DLC packages from its dlc
folder on that first start); Play's automatic start is confirmed on its v0.5.1 and v0.6.0. If Play
ever stops in the menus, start your chapter from the game's menu. Wrexxial's v0.3.2 and later delete, each time the game
starts, every DLC package missing from the dlc_packages.txt next to harmonyrecomp.exe: the editor and the Mod Loader
add their levels to that file. Start the game from the Mod Loader (Start the game): it puts the list right just before
the game starts and checks that your chapters loaded. If the game was started some other way after an update, reinstall
the levels from the loader's list. This covers the game the tools are set to: another Wrexxial v0.3.2+ install that
uses the same Documents\\harmonyrecomp folder, started on its own, deletes them too.

On Linux (Steam Deck, or any Steam with Proton): add "HoD Tools.exe" to Steam as a non-Steam game and set it to
run with Proton (the same version as the game). Proton has no WebView2, so the tools open in your browser there
(keep the HoD Tools window open while you use them). If no browser opens, open them yourself:
http://localhost:8765/ for the editor, http://localhost:8765/enemies for the Enemy Maker and
http://localhost:8780/ for the Mod Loader. The tools work with the game's Windows build (under Proton
too); Wrexxial's native Linux build (v0.6.0 and later) is not supported by them.

Your levels are kept in "HoD Editor Files\\projects". The guide is "HoD Level Editor Guide.pdf".

Updating: close HoD Tools, then unzip the new version over the old one, into the same place (let it replace the
files). Never delete or replace the "HoD Editor Files" folder: it holds your levels, tilesets and prefabs, the
editor's unsaved drafts, the Mod Loader's list, its copies of game files that game mods change, and your save backups.

Game mods change game files only while they are on: the Mod Loader keeps the game's own copy (in "HoD Editor Files",
one set per game) and puts it back when you turn them off. Turn such mods off before moving the game to another folder. A mod that changes a game file is made from your own copy of it (the tools carry none).

Playing online together takes the same chapters at the same numbers and the same game mods. The Mod Loader's top bar
shows your set code: players with the same code have the same setup. "Export list..." saves your setup as a .hodlist
file (with the files in it, if you like); the others use "Import list..." (or drop the file on the window) to set up
the same: every chapter and game mod is found by its SHA-256 hash, so it is exactly the same file.

The HoD proxy: Play's fast start, and levels with cloned enemies (made in the Enemy Maker) or custom enemies made
from base-game ones, need "dxgi.dll" (the HoD proxy) and a "hodmods" folder next to harmonyrecomp.exe; the tools put
them there and keep them up to date. An empty file "fastplay.off" in "hodmods" turns the fast start off. After
updating the game, open the Mod Loader or the editor once before playing such levels (until then a stage with
cloned enemies stops the game).

To remove the tools completely: uninstall your chapters in the Mod Loader and close the game. Then, next to
harmonyrecomp.exe: if there is a "dxgi.chain.dll" (another mod's dxgi.dll, such as ReShade, kept by the proxy),
delete "dxgi.dll" and rename "dxgi.chain.dll" to "dxgi.dll"; otherwise delete "dxgi.dll" only if you didn't put one
there yourself (ReShade and the like use that name too). Then delete the "hodmods" folder.

Optional: ffmpeg.exe in "HoD Editor Files" lets the editor import mp3/ogg/flac music (WAV and MIDI work
without it); VLC (videolan.org) renders MIDI with SoundFonts.

GNU GPL version 3 or later (LICENSE.txt), the docs CC BY-SA 4.0 (LICENSE-docs.txt); levels, music packs and mods you make with it are yours (NOTICE.txt). An unofficial fan tool, not affiliated with Konami; it contains no game files and works
with your own copy of the game. NOTICE.txt lists the third-party parts (Python, NumPy, Pillow, pefile, Nuitka, Lua, wasm3, WAMR, LLVM and python-fsb5's
Vorbis table) and their licenses.
CHANGELOG.txt lists what changed in each version.
"""


def copy_tree(src, dst, skip=()):
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in skip and d != "__pycache__"]
        rel = os.path.relpath(root, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files:
            if not f.endswith((".pyc", ".pyo")) and f not in skip:
                shutil.copy2(os.path.join(root, f), os.path.join(dst, rel, f))


def missing_build_inputs(tools_src, tools_out):
    """The files of BUILD_INPUTS (C++ sources and headers, under tools_src) that tools_out lacks or holds different:
    [relative path]. Test files (test_*) are not inputs."""
    out = []
    for d in BUILD_INPUTS:
        base = os.path.join(tools_src, *d.split("/"))
        if not os.path.isdir(base):
            out.append(d + "/")
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                if not f.endswith((".cpp", ".h")) or f.startswith("test_") or f.endswith("_test.cpp"):
                    continue
                rel = os.path.relpath(os.path.join(root, f), tools_src)
                dst = os.path.join(tools_out, rel)
                with open(os.path.join(root, f), "rb") as a:
                    want = a.read()
                try:
                    with open(dst, "rb") as b:
                        same = b.read() == want
                except OSError:
                    same = False
                if not same:
                    out.append(rel.replace(os.sep, "/"))
    return out


def examples_without_builds(folder):
    """The .hodmod files under `folder` (the shipped examples) that have a behaviour block or features but no "builds"
    list: [path relative to folder]. The Mod Loader refuses such a mod ("made for  only", hodmod.py), so an example
    packed before the list was added must be packed again (examples/wasm/pack_hodmod.py)."""
    bad = []
    for dp, _, fs in os.walk(folder):
        for f in sorted(fs):
            if not f.lower().endswith(".hodmod"):
                continue
            p = os.path.join(dp, f)
            try:
                with zipfile.ZipFile(p) as z:
                    m = json.loads(z.read("hodmod.json").decode("utf-8"))
            except (OSError, KeyError, ValueError, zipfile.BadZipFile):
                bad.append(os.path.relpath(p, folder) + " (unreadable)")
                continue
            if (m.get("behaviour") or m.get("features")) and not m.get("builds"):
                bad.append(os.path.relpath(p, folder))
    return bad


def missing_tracked_data(root, tools_out):
    """The git-tracked files of the shipped tools folders (TOOL_DIRS but bin) that are data, not Python, and that
    tools_out lacks: [path relative to tools/]. Tests (test_*, test/ and tests/ folders), each folder's own skips and
    DATA_SKIP don't count, nor a tracked file this working tree has deleted. Raises SystemExit when git can't list them."""
    dirs = ["tools/" + d for d in TOOL_DIRS if d != "bin"]
    try:
        r = subprocess.run(["git", "ls-files", "-z", "--"] + dirs, cwd=root, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise SystemExit("git can't list the tools' tracked files (%s): build the package from a git checkout" % e)
    if r.returncode:
        raise SystemExit("git ls-files failed: %s" % r.stderr.decode("utf-8", "replace").strip())
    out = []
    for p in r.stdout.decode("utf-8").split("\0"):
        if not p.startswith("tools/"):
            continue
        rel = p[len("tools/"):]
        parts = rel.split("/")
        if (rel.endswith((".py", ".pyc", ".pyo")) or parts[-1].startswith("test_") or
                any(x in ("test", "tests", "__pycache__") for x in parts[:-1])):
            continue
        if (any(fnmatch.fnmatchcase(rel, pat) for pat in DATA_SKIP) or
                any(x in (TOOL_DIRS.get(parts[0]) or ()) for x in parts[1:])):
            continue
        if os.path.isfile(os.path.join(root, *p.split("/"))) and not os.path.isfile(os.path.join(tools_out, *parts)):
            out.append(rel)
    return sorted(out)


PROXY_LICENSES = """{name}: compiled into the HoD proxy (HoD Editor Files\\tools\\bin\\hodproxy\\dxgi.dll) for its behaviour
engine, from {src}. Its license follows.

"""


def proxy_licenses(dst):
    """Lua's and wasm3's MIT notices (both are compiled into the HoD proxy the package ships, from
    tools/hodproxy/behaviour): Lua-LICENSE.txt (the notice at the end of lua.h) and wasm3-LICENSE.txt, into dst."""
    beh = os.path.join(TOOLS, "hodproxy", "behaviour")
    try:
        with open(os.path.join(beh, "lua", "lua.h"), encoding="utf-8") as f:
            lua_h = f.read()
        with open(os.path.join(beh, "wasm3", "LICENSE"), encoding="utf-8") as f:
            wasm3 = f.read()
    except OSError as e:
        raise SystemExit("the proxy's Lua or wasm3 license can't be read: %s" % e)
    at = lua_h.rfind("* Copyright (C)")
    end = lua_h.find("****/", at)
    if at < 0 or end < 0 or "Permission is hereby granted" not in lua_h[at:end]:
        raise SystemExit("lua.h's copyright notice was not found at its end")
    notice = "\n".join(ln.strip()[1:].strip() if ln.strip().startswith("*") else ln.strip()
                       for ln in lua_h[at:end].splitlines()).strip().rstrip("*").strip() + "\n"
    os.makedirs(dst, exist_ok=True)
    for name, src, text, out in (("Lua 5.4", "tools/hodproxy/behaviour/lua", notice, "Lua-LICENSE.txt"),
                                 ("wasm3", "tools/hodproxy/behaviour/wasm3", wasm3, "wasm3-LICENSE.txt")):
        with open(os.path.join(dst, out), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(PROXY_LICENSES.format(name=name, src=src) + text)


def python_runtime():
    base, site = sys.base_prefix, next(p for p in sys.path if p.endswith("site-packages"))
    dst = os.path.join(FILES, "python")
    os.makedirs(dst)
    for f in os.listdir(base):
        if f.lower().endswith((".exe", ".dll")) or f in ("LICENSE.txt",):
            shutil.copy2(os.path.join(base, f), dst)
    copy_tree(os.path.join(base, "DLLs"), os.path.join(dst, "DLLs"))
    copy_tree(os.path.join(base, "Lib"), os.path.join(dst, "Lib"), skip=PY_SKIP)
    for p in SITE_PACKAGES:
        if os.path.isdir(os.path.join(site, p)):
            copy_tree(os.path.join(site, p), os.path.join(dst, "Lib", "site-packages", p), skip=("tests",))
    lack = [m for m in SITE_MODULES + ("ordlookup",) if not os.path.exists(os.path.join(site, m))]
    if lack:   # (without pefile every code mod is off at each start: never ship that)
        raise SystemExit("this Python has no pefile (%s missing in %s): pip install pefile" % (", ".join(lack), site))
    for m in SITE_MODULES:
        shutil.copy2(os.path.join(site, m), os.path.join(dst, "Lib", "site-packages", m))
    for d in os.listdir(site):   # licences of the bundled packages
        if d.lower().startswith(("numpy-", "pillow-", "capstone-", "pefile-")) and d.endswith(".dist-info"):
            copy_tree(os.path.join(site, d), os.path.join(dst, "Lib", "site-packages", d))


def bundled_licenses():
    """The license files of what the compiled program has built in, in HoD Editor Files\\licenses: Python (its
    LICENSE.txt also covers the libraries it ships, such as OpenSSL and libffi), NumPy (with the code it bundles),
    Pillow, pefile, capstone and Nuitka's runtime."""
    site = next(p for p in sys.path if p.endswith("site-packages"))
    dst = os.path.join(FILES, "licenses")
    os.makedirs(dst, exist_ok=True)
    shutil.copy2(os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(dst, "Python-LICENSE.txt"))
    for d in sorted(os.listdir(site)):
        name = d.split("-")[0].lower()
        if not (d.endswith(".dist-info") and name in ("numpy", "pillow", "pefile", "capstone", "nuitka")):
            continue
        info = os.path.join(site, d)
        lic = os.path.join(info, "licenses")
        if os.path.isdir(lic):
            copy_tree(lic, os.path.join(dst, name))
        else:
            os.makedirs(os.path.join(dst, name), exist_ok=True)
            for f in os.listdir(info):
                if f.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                    shutil.copy2(os.path.join(info, f), os.path.join(dst, name, f))
    missing = [n for n in ("numpy", "pillow", "pefile", "capstone", "nuitka")
               if not os.path.isdir(os.path.join(dst, n)) or not os.listdir(os.path.join(dst, n))]
    if missing:
        raise SystemExit("license files not found for: %s" % ", ".join(missing))


def ship_steam_dll(tools):
    """Put Valve's steam_api64.dll (SDK redistributable_bin\\win64) in tools/modloader/steam/, where steamapi.find_dll
    looks. The SDK Access Agreement 1.1(b) allows distributing the redistributable_bin files with our software.
    Source: steamworks_sdk_165.zip in the repo root (gitignored), else a copy in tools/modloader/loader_data/steam."""
    import io
    name = "steam_api64.dll"
    data = None
    sdk = os.path.join(ROOT, "steamworks_sdk_165.zip")
    if os.path.isfile(sdk):
        try:
            with zipfile.ZipFile(sdk) as z:
                data = z.read("sdk/redistributable_bin/win64/" + name)
        except (OSError, KeyError, zipfile.BadZipFile):
            data = None
    if data is None:
        p = os.path.join(TOOLS, "modloader", "loader_data", "steam", name)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                data = f.read()
    if not data or data[:2] != b"MZ":
        raise SystemExit("steam_api64.dll not found: put steamworks_sdk_165.zip in the repo root (the Online button needs it)")
    out = os.path.join(tools, "modloader", "steam")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name), "wb") as f:
        f.write(data)
    with io.open(os.path.join(out, "README.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("steam_api64.dll is Valve's Steamworks SDK redistributable (SDK 1.65), shipped under the Steamworks SDK\n"
                "Access Agreement. The Mod Loader's Online button uses it to play over Steam. It is unchanged.\n")


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(FILES)
    compiled = "--python" not in sys.argv
    tools = os.path.join(FILES, "tools")
    if compiled:   # the one compiled program (tools/build_exe.py), its libraries and the two pages
        if not os.path.isfile(os.path.join(EXE_DIST, "hodtools.exe")):
            raise SystemExit("build the program first: python tools/build_exe.py")
        sys.path.insert(0, TOOLS)
        import build_exe
        from hodlib.version import VERSION as now
        try:
            with open(os.path.join(EXE_DIST, build_exe.STAMP)) as f:
                built = json.load(f)
        except (OSError, ValueError):
            built = {}
        if built.get("version") != now or built.get("sources") != build_exe.sources_hash():
            raise SystemExit("the compiled program is older than the tools (built as %s; the tools are %s, or a source "
                             "changed since): run python tools/build_exe.py again" % (built.get("version", "unknown"), now))
        copy_tree(EXE_DIST, tools, skip=("loader_data", build_exe.STAMP))   # (never a test run's settings, lists or backups)
        hs = os.path.join(tools, "hodsense")   # (a selftest or a run of the built program writes this PC's files there)
        for d in ("shots", "runs"):
            shutil.rmtree(os.path.join(hs, d), ignore_errors=True)
        for d in (hs, os.path.join(hs, "data")):
            for f in build_exe.HODSENSE_LOCAL:
                if os.path.isfile(os.path.join(d, f)):
                    os.remove(os.path.join(d, f))
    else:
        python_runtime()
        for f in TOOL_FILES:
            os.makedirs(tools, exist_ok=True)
            shutil.copy2(os.path.join(TOOLS, f), tools)
        for d, skip in TOOL_DIRS.items():
            copy_tree(os.path.join(TOOLS, d), os.path.join(tools, d), skip=skip or ())
    wamr = os.path.join(tools, "bin", "wamr")   # (the compiled WASM tier's tools, tools/build_exe.py build_wamr_tools)
    lack = [f for f in WAMR_FILES if not os.path.isfile(os.path.join(wamr, f))]
    if lack:   # (without them every WASM mod still runs, on wasm3; a release ships them: the user's rule, 2026-12-01)
        raise SystemExit("the package lacks tools/bin/wamr/%s: run python tools/build_exe.py again" % ", ".join(lack))
    if not os.path.isfile(os.path.join(tools, "bin", "luacheck", "hodluac.exe")):   # (the Lua check at Add: hodlib/luacheck)
        raise SystemExit("the package lacks tools/bin/luacheck/hodluac.exe: run python tools/build_exe.py again")
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    from hodlib import proxyrelease   # (the HoD proxy it ships holds no mod-specific code: HOD_RETIRED_NATHAN, user
    proxyrelease.check_file(os.path.join(tools, "bin", "hodproxy", "dxgi.dll"))   # 2026-12-01)
    ship_steam_dll(tools)   # (the Steam tunnel's Online button needs it; Valve's SDK agreement 1.1(b), user 2026-12-06)
    dana = proxyrelease.dana_files(tools, TOOLS)
    if compiled:   # (the program's own module list, from Nuitka's report: tools/build_exe.py)
        if "modules" not in built:
            raise SystemExit("the compiled program has no module list (built_from.json): run python tools/build_exe.py again")
        dana += proxyrelease.dana_modules(built["modules"])
    if dana:   # (the user's rule, 2026-12-01: no compiled Dana mods in a release)
        raise SystemExit("the package has Dana's ported module code in it: %s%s (tools/build_exe.py LEFT_OUT, TOOL_DIRS "
                         "here)" % (", ".join(dana[:8]), " ..." if len(dana) > 8 else ""))
    from hodlib import shippedmods   # (Dana's CVHDmods ports no longer ship: the user, 2026-12-02; FORMER)
    mods_out = os.path.join(tools, "modloader", "mods")
    gone_dana = sorted(f for f in (os.listdir(mods_out) if os.path.isdir(mods_out) else [])
                       if os.path.splitext(f)[0].lower() in shippedmods.FORMER)
    if gone_dana:
        raise SystemExit("the package has Dana's mods in modloader/mods: %s (they no longer ship: tools/make_hodmods.py "
                         "builds them into tools/dana_mods)" % ", ".join(gone_dana))
    lack = missing_tracked_data(ROOT, tools)
    if lack:   # (a data file the tools read at run time, left out of the package)
        raise SystemExit("the package lacks these tracked data files: %s%s (tools/build_exe.py DATA or DATA_FILES, or "
                         "DATA_SKIP here when it doesn't ship)" % (", ".join(lack[:8]), " ..." if len(lack) > 8 else ""))
    gone = missing_build_inputs(TOOLS, tools)
    if gone:   # (what clone building compiles on the player's PC: a mod needing it could never be turned on)
        raise SystemExit("the package lacks what clone building compiles on the player's PC: %s%s (tools/build_exe.py "
                         "DATA, TOOL_DIRS here)" % (", ".join(gone[:8]), " ..." if len(gone) > 8 else ""))
    proxy_licenses(os.path.join(FILES, "licenses"))   # (Lua and wasm3 are compiled into the proxy both kinds ship)
    shutil.copy2(os.path.join(TOOLS, "hodlib", "fsb5", "LICENSE.txt"),   # (python-fsb5's table: hodlib/fsb5vorbis.py)
                 os.path.join(FILES, "licenses", "python-fsb5-LICENSE.txt"))
    sf = os.path.join(FILES, "toolchain", "soundfonts")
    os.makedirs(sf)
    for f in ("README.md", "demo_castle.mid"):
        shutil.copy2(os.path.join(ROOT, "toolchain", "soundfonts", f), sf)
    for d in ("projects", "tilesets"):
        os.makedirs(os.path.join(FILES, d))
    # example levels: the editor copies each into projects/ once (server.py add_example_levels), so an update
    # unzipped over the old folder never overwrites a player's edited copy
    os.makedirs(os.path.join(FILES, "examples", "levels"))
    for f in EXAMPLE_LEVELS:
        shutil.copy2(os.path.join(ROOT, "examples", "levels", f), os.path.join(FILES, "examples", "levels"))
    # enemies made from scratch read the game's enemy contract here (hodlib/scratch/guestlib.py CONTRACT: ROOT/docs/research)
    os.makedirs(os.path.join(FILES, "docs", "research"))
    shutil.copy2(os.path.join(ROOT, "docs", "research", "enemy_contract.json"), os.path.join(FILES, "docs", "research"))
    if compiled:   # (one window with both tools; no console)
        if not os.path.isfile(HOST_EXE):
            raise SystemExit("build the window first: python tools/build_host.py")
        shutil.copy2(HOST_EXE, OUT)
        lic = sorted(glob.glob(os.path.join(WEBVIEW2_LICENSE, "*", "LICENSE.txt")))
        if lic:
            os.makedirs(os.path.join(FILES, "licenses"), exist_ok=True)
            shutil.copy2(lic[-1], os.path.join(FILES, "licenses", "WebView2-SDK-LICENSE.txt"))
        bundled_licenses()
    else:
        for name, what, arg in (("HoD Level Editor", "editor", "editor"), ("HoD Mod Loader", "loader", "loader")):
            with open(os.path.join(OUT, name + ".cmd"), "w", newline="\r\n") as f:
                f.write(LAUNCHER.format(title=name, what=what, arg=arg))
    sys.path.insert(0, TOOLS)
    from hodlib.version import NUMERIC, VERSION
    if compiled and os.path.isfile(HOST_EXE):   # (the window's file version is set by tools/build_host.py from version.py)
        import pefile
        pe = pefile.PE(HOST_EXE, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        fi = (getattr(pe, "VS_FIXEDFILEINFO", None) or [None])[0]
        have = "%d.%d.%d.%d" % (fi.FileVersionMS >> 16, fi.FileVersionMS & 0xFFFF, fi.FileVersionLS >> 16, fi.FileVersionLS & 0xFFFF) if fi else "none"
        pe.close()
        if have != NUMERIC:
            raise SystemExit("HoD Tools.exe is version %s, the tools are %s: run python tools/build_host.py again" % (have, NUMERIC))
    with open(os.path.join(OUT, "README.txt"), "w", newline="\r\n") as f:
        f.write(README.replace("{version}", VERSION))
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(OUT, "LICENSE.txt"))
    shutil.copy2(os.path.join(ROOT, "LICENSE-docs"), os.path.join(OUT, "LICENSE-docs.txt"))   # (docs: CC BY-SA 4.0)
    shutil.copy2(os.path.join(ROOT, "NOTICE.md"), os.path.join(OUT, "NOTICE.txt"))
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        top = next((ln for ln in f if ln.startswith("## ")), "")
    if not top.startswith("## " + VERSION):   # (the newest section names the version being packaged, not "Unreleased")
        raise SystemExit("CHANGELOG.md's newest section is %r: name it ## %s (date) first" % (top.strip(), VERSION))
    shutil.copy2(os.path.join(ROOT, "CHANGELOG.md"), os.path.join(OUT, "CHANGELOG.txt"))   # what changed in each version
    if os.path.exists(GUIDE):
        src = os.path.join(ROOT, "docs", "guide")   # (the PDF is made from these: python tools/make_guide.py)
        newest = max((os.path.getmtime(os.path.join(d, f)) for d, _, fs in os.walk(src) for f in fs), default=0)
        if newest > os.path.getmtime(GUIDE):
            raise SystemExit("the guide PDF is older than docs/guide: run python tools/make_guide.py again")
        shutil.copy2(GUIDE, OUT)
    else:
        print("note: no guide yet at", GUIDE)
    # the .hodmod guides, for modders and their AIs (same docs\ path the reference names)
    os.makedirs(os.path.join(OUT, "docs"), exist_ok=True)
    for f in ("HODMOD_REFERENCE_FOR_AI.md", "MARKUP_AND_BUILD.md") + MOD_DOCS:
        os.makedirs(os.path.dirname(os.path.join(OUT, "docs", f)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, "docs", f), os.path.join(OUT, "docs", f))
    # the editor autocomplete for hod.* scripts (docs/HOD_AUTOCOMPLETE.md): the annotations (the how-to has the .luarc.json)
    lu = os.path.join(OUT, "docs", "luals")
    os.makedirs(lu, exist_ok=True)
    shutil.copy2(os.path.join(ROOT, "tools", "hodlib", "luals", "hod_api.lua"), lu)
    # the WebAssembly behaviour mod examples (built .hodmod files, their C sources and build scripts; rebuilding needs
    # the source checkout's tools/hodlib, its README says so)
    shutil.copytree(os.path.join(ROOT, "examples", "wasm"), os.path.join(OUT, "examples", "wasm"),
                    ignore=shutil.ignore_patterns("test_*.py", "__pycache__", "*.pyc"))
    stale = examples_without_builds(os.path.join(OUT, "examples"))
    if stale:
        raise SystemExit("these example .hodmod files have no \"builds\" list, so the Mod Loader refuses them: %s "
                         "(pack them again with examples/wasm/pack_hodmod.py)" % ", ".join(stale))
    import leakcheck   # (nothing that ships may name this PC's user folder: notes, logs, debug paths in a DLL or exe)
    msis = [f for _, _, fs in os.walk(OUT) for f in fs if f.lower().endswith(".msi")]
    if msis:   # (no driver installer in a package: the ViGEmBus driver is the player's own install, user 2026-12-06)
        raise SystemExit("the package carries a driver installer: %s" % ", ".join(msis))
    leaks = leakcheck.scan([OUT])
    if leaks:
        raise SystemExit("these packaged files name your user folder; fix them before releasing:\n  " +
                         "\n  ".join(os.path.relpath(p, OUT) for p in leaks))
    z = os.path.join(DIST, "HoD-Editor-%s.zip" % VERSION)
    old = os.path.join(DIST, "HoD-Editor.zip")
    if os.path.exists(old):   # (the unnumbered zip of earlier builds)
        os.remove(old)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for root, _, files in os.walk(OUT):
            for f in files:
                full = os.path.join(root, f)
                zf.write(full, os.path.relpath(full, OUT))
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(OUT) for f in fs)
    print("package: %s (%.0f MB), zip: %s (%.0f MB)" % (OUT, size / 1e6, z, os.path.getsize(z) / 1e6))


if __name__ == "__main__":
    main()
