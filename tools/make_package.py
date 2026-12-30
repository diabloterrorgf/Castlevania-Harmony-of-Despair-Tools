"""Build the drop-in package of the level editor and the mod loader.

  python tools/build_exe.py               (first: compiles the tools into work/exe/tools)
  tools/recompfork/pc_kit.py              (first, too: the part that makes OpenHoD on the player's PC, into openhod_kit)
  python tools/make_package.py --openhod-tree TREE [--openhod-kit FOLDER]    -> dist/HoD Editor/ and dist/HoD-Editor-<version>.zip
  python tools/make_package.py --python   the older kind: a copy of this Python and the tools' scripts

Unzip it into the game's folder (where OpenHoD.exe is) and double-click a launcher: nothing to install.
The package holds one compiled program (hodtools.exe, with numpy, Pillow, pefile and capstone built in) and only this project's
tools; no game files. It also runs under Proton/Wine. The editor builds its library from the player's own game files
on first start.
"""
import fnmatch
import glob
import hashlib
import json
import os
import re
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
FIX_ONLINE = os.path.join(ROOT, "tools", "host", "Fix online on a new PC.bat")   # (lets Windows fetch the certificates that room codes and updates need)

# The tools a player needs (the rest of tools/ is for development: reverse engineering, test drivers, ...).
TOOL_FILES = ["start.py", "extract_library.py", "extract_portraits.py", "extract_sprites.py", "extract_gimmick_sprites.py", "import_music.py",
              "play_chapter.py", "dev_unlock_lib.py", "dump_guest.py"]   # (Play: straight into the stage)
TOOL_DIRS = {"hodlib": None, "editor": ("tests",), "modloader": ("loader_data", "dana"), "bin": None, "enemyai": None,   # (bin: hodxex, the HoD proxy; enemyai: the engine built into clone modules)
             "charhost": ("test_template.py", "test_build.py"),   # (character host templates and the host build: playerhost)
             "enemyhost": None,
             # (Game-sense, the "hodsense" command: this PC's settings (hodsense.local.json), its shots, runs and caches never ship)
             "hodsense": ("shots", "runs", "hodsense.local.json", "item_names.json", "selftest_overlay.png", ".last_menu_press")}   # (the enemy module template catalogue, read by hodlib/behaviourmod.py: spec v0.30)
# (Dana's ported mods' compiled module code, tools/nathanmodule and tools/cotmmodule, is never packaged: the user's rule,
# 2026-12-01; hodlib/proxyrelease.py DANA_PACKAGES, checked in main() for both kinds.)
# The C++ that is compiled for a module (a phone does it with the app's kit): every file of these folders must be in the package, in both kinds
# (missing_build_inputs; 0.5.0 shipped without the module src folders, so mods needing them could not be turned on).
BUILD_INPUTS = ("enemyai",)
# What Python itself brings beside hodtools.exe, which doesn't start without it (hodlib/msruntime.py: the rest never ships).
PYTHONS = tuple("HoD Editor Files/%s/%s" % (d, n) for d in ("tools", "python") for n in ("vcruntime140.dll", "vcruntime140_1.dll"))   # (python: --python)
# The git-tracked data files (not Python) of the shipped tools folders that don't ship (missing_tracked_data: every other
# one must be in the package, so a new data folder can't be left out of tools/build_exe.py DATA unnoticed, as 0.5.6's
# rom_art, ai_placement and game_sound_marks.txt nearly were). Patterns are relative to tools/.
DATA_SKIP = ("hodlib/aos_pictures.json", "hodlib/hodis_pictures.json",   # (where rom_enemy_tables.py finds two games' pictures; what ships is hodlib/rom_enemies)
             "hodlib/enemy_looks.json", "hodlib/ooe_loudness.json",   # (what rom_enemy_tables.py measured; the gains ship in hodlib/rom_enemies/ooe.json)
             "hodlib/rom_art/*.png",       # (generated test art: ooe_glyphs.refectio_generated makes it in code)
             "modloader/builtin/*",        # (make_hodmods.py's inputs: built into the .hodmod files of modloader/mods)
             "modloader/dana/*",           # (pack_dana_mods.py's: Dana's five mods as folders, packed into modloader/mods)
             "modloader/k7_golden.json",   # (test_k7_builtins.py's record of the compiled versions)
             "enemyai/*_test.cpp",         # (the AI engine's own tests)
             "charhost/moves/offline/*",   # (the move library's offline test bench: engine_test.cpp, lua_run.c)
             "hodlib/data/uuid_vectors.json", "charhost/builder_format1.json", "hodlib/save_place_cases.txt",   # (read by tests only)
             "hodsense/recorder/*")        # (Game-sense's video recorder source: `record` is refused in the compiled program)
MOD_DOCS = ("research/behaviour_api/BEHAVIOUR_API_SPEC.md", "research/ENEMY_LUA_CALLS.md", "research/ROM_ART_RECIPES.md",
            "research/CHEST_POOLS.md", "HODSENSE_FOR_MOD_CREATORS.md", "HOD_AUTOCOMPLETE.md",   # (docs\ beside the reference, at the paths it names)
            "research/behaviour_api/SCRIPT_VALUES.md", "ENEMY_LUA_GUIDE.md")   # (test_packaged_docs.py follows what they point at)
# The examples for mod makers (examples/README.md): what git has of them, without our own test scripts
EXAMPLES = ("README.md", "draw_helpers/", "lua/", "mod_enemies/", "rom_art/", "script_features/", "silly_soma_item/", "wasm/")
GUIDE_PICTURES = "tools/editor/static/enemy_guide/"   # (docs/ENEMY_LUA_GUIDE.md shows them; in the package they lie beside it)
EXAMPLE_LEVELS = ("Group Switch Example.json",   # (examples/levels: made by examples/build_*_example.py)
                  "Twenty Foes Example.json", "Long Rampart Example.json",
                  "Lever House Example.json", "Crumbling Well Example.json", "Castle Brawl Example.json",
                  "Exploding Barrels Example.json")
EXAMPLE_PICTURES = ("long_rampart_night.png",) + tuple("castle_brawl_%s_%d.png" % (n, k) for n, count in (("walk", 6), ("down", 4))
                                                       for k in range(count)) + \
    ("exploding_barrels_barrel.png", "exploding_barrels_table.png") + tuple("exploding_barrels_%s_%d.png" % (n, k) for n, count in (("blast", 8), ("broken", 5))
                                                                              for k in range(count))   # (examples/levels/assets: background pictures and enemies of their own)
EXAMPLE_MUSIC = tuple("BGM_U_BONES_HURRY" + ext for ext in (".json", ".xsb", ".xwb"))   # (examples/levels/music: their own tracks; the editor makes the preview)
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
"%~dp0HoD Editor Files\\python\\python.exe" -I "%~dp0HoD Editor Files\\tools\\start.py" {arg} --ask-terms %*
if errorlevel 1 pause
"""

README = """HoD Tools {version}
===================================

HoD Tools goes with OpenHoD: Castlevania: Harmony of Despair on your PC, made anew from your own copy of the game. There are
no game files in here.

Unzip this folder anywhere you may write, for example D:\\HoD Tools. There is nothing to install: no Python and no browser needed.
If Windows shows "Windows protected your PC" at the first start: the program is new and not signed. Press "More info", then
"Run anyway".

  HoD Tools.exe            everything in one window, a tab each:
                             Mod Loader     installs OpenHoD, chapters (.hodchapter), game mods (.hodmod) and music
                                            packs (.hodmusic), and starts the game
                             Level Editor   make and play your own chapters
                             Enemy Maker    make enemies of your own, usable in any level
                           It opens on the Mod Loader ("HoD Tools.exe editor" opens on the editor,
                           "HoD Tools.exe enemies" on the Enemy Maker). Closing the window stops the tools, not the game.
  HoD Level Editor Guide.pdf   the guide: every step, with pictures
  Fix online on a new PC.bat   for a new Windows that can't reach the room codes (see "Playing online")

OpenHoD from your own Xbox 360 files: press "Install OpenHoD" in the window HoD Tools shows first (later: in the Mod Loader,
Settings, "Install or update OpenHoD"). Choose the folder with the game, title update 2 and your DLC. Your PC
makes the game's program from them, once; that takes a few minutes on a fast PC and up to half an hour on a slow one. All it
needs is in this download ("HoD Editor Files\\openhod_kit", with the licenses of its parts), but for Microsoft's
Visual C++ Runtime: if Windows lacks it, HoD Tools says so first, with a button that
opens Microsoft's download in your browser.

First steps
  1. Start HoD Tools. The first time it asks for your OpenHoD: choose the one it found, or "I already have OpenHoD" and its folder,
     or "Install OpenHoD" (see above, and section 1 of the guide).
  2. Press "Start the game" once and close the game when you see its title. HoD Tools unpacks your
     DLC when it makes OpenHoD; DLC you put into the dlc folder by hand later is unpacked by the next start.
  3. Open the Level Editor. The first time it builds its library from your game files (a few minutes).
You don't need any DLC to make and play levels and characters; with official DLC you have more tiles, enemies, music and
characters to build with. A level or a mod that uses something from a DLC needs that DLC.

Start the game from the Mod Loader when you play with mods or with levels of others. After that, Steam or a shortcut starts it
with the same game mods. After "Play" in the Level Editor leave HoD Tools open until the game is closed: it puts your save back then.

Your levels are in "HoD Editor Files\\projects".

Updating: close HoD Tools, then unzip the new version over the old one, into the same place (let it replace the files). Never delete
the "HoD Editor Files" folder: it holds your levels, tilesets, prefabs and drafts, the Mod Loader's list and your save backups.

Playing online: everyone needs the same version of OpenHoD, the same map DLC (character and music DLC may differ), the same level, and
the same game mods where they change the game for others. "Export list..." saves your setup as one file; the others use "Import list...".
If the Mod Loader says "Room codes don't work right now" on a new PC: close HoD Tools, run "Fix online on a new PC.bat" once, and
start again. Windows then fetches a certificate it lacks. The file installs nothing else and needs no administrator.

Do you play on the older PC build? These tools and their guide are about OpenHoD. Use the tools 0.10.1 or older with that
game, with the readme and the guide that came with them.

To remove the tools: take your chapters and mods out in the Mod Loader, then delete this folder (your own levels are in it, too).
OpenHoD goes on without it.

Optional: ffmpeg.exe in "HoD Editor Files" lets the editor import mp3/ogg/flac music (WAV and MIDI work without it); VLC
(videolan.org) renders MIDI with SoundFonts.

GNU GPL version 3 or later (LICENSE.txt), the docs CC BY-SA 4.0 (LICENSE-docs.txt); levels, music packs and mods you make with it are yours (NOTICE.txt). An unofficial fan tool, not affiliated with Konami; it contains no game files and works
with your own copy of the game. NOTICE.txt lists the third-party parts (Python, NumPy, Pillow, pefile, Nuitka, Lua, wasm3, WAMR, LLVM and python-fsb5's
Vorbis table; Clang, LLD and the ReXGlue SDK in openhod_kit) and their licenses.
TERMS.txt holds the Terms of Service: by using the tools you accept them. PRIVACY.txt says what the programs store and send.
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


def ship_docs(out):
    """What a mod maker (or their AI) reads and copies from: docs\\ and examples\\ of the package folder `out`."""
    # the .hodmod guides, for modders and their AIs (same docs\ path the reference names)
    os.makedirs(os.path.join(out, "docs"), exist_ok=True)
    for f in ("HODMOD_REFERENCE_FOR_AI.md", "MARKUP_AND_BUILD.md") + MOD_DOCS:
        os.makedirs(os.path.dirname(os.path.join(out, "docs", f)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, "docs", f), os.path.join(out, "docs", f))
    guide = os.path.join(out, "docs", "ENEMY_LUA_GUIDE.md")
    with open(guide, encoding="utf-8", newline="") as f:
        text = f.read()
    with open(guide, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("(../" + GUIDE_PICTURES, "(enemy_guide/"))
    os.makedirs(os.path.join(out, "docs", "enemy_guide"))
    for n in tracked(GUIDE_PICTURES):
        shutil.copy2(os.path.join(ROOT, *n.split("/")), os.path.join(out, "docs", "enemy_guide"))
    # the editor autocomplete for hod.* scripts (docs/HOD_AUTOCOMPLETE.md): the annotations (the how-to has the .luarc.json)
    lu = os.path.join(out, "docs", "luals")
    os.makedirs(lu, exist_ok=True)
    shutil.copy2(os.path.join(ROOT, "tools", "hodlib", "luals", "hod_api.lua"), lu)
    # (the WebAssembly ones hold built .hodmod files, their C sources and build scripts; rebuilding needs the source
    # checkout's tools/hodlib, their README says so)
    for n in example_files():
        to = os.path.join(out, "examples", *n.split("/"))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, "examples", *n.split("/")), to)


def tracked(folder):
    """The files git has in a folder of the checkout: [path from its top]. So nothing left over in the folder ships."""
    r = subprocess.run(["git", "ls-files", "-z", folder], cwd=ROOT, capture_output=True)
    if r.returncode:
        raise SystemExit("git can't list %s: %s" % (folder, r.stderr.decode("utf-8", "replace").strip()))
    return [n for n in r.stdout.decode("utf-8").split("\0") if n]


def example_files():
    """The files of EXAMPLES: [path relative to examples/]."""
    names = [n[len("examples/"):] for n in tracked("examples")]
    return [n for n in names if n.startswith(EXAMPLES) and not re.match(r"test_.*\.py$", n.rsplit("/", 1)[-1])]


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


KIT = os.path.join(ROOT, "openhod_kit")   # what tools/recompfork/pc_kit.py makes: with it the player's PC makes OpenHoD (modloader/pc_make.py)


def option(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[:-1] else None


def openhod_kit(kit, files):
    """The compiler, its parts and our finished program go into the package, for everybody (user, 2026-12-26): only whole, from committed
    sources, and without the last kit's hashes."""
    try:
        with open(os.path.join(kit, "files.json"), encoding="utf-8") as f:
            rows = json.load(f)
        with open(os.path.join(kit, "made_from.json"), encoding="utf-8") as f:
            source = json.load(f)
    except (OSError, ValueError):
        raise SystemExit("no part that makes OpenHoD at %s: run tools/recompfork/pc_kit.py first" % kit)
    if source.get("dirty"):
        raise SystemExit("openhod_kit was made from sources that aren't committed: run tools/recompfork/pc_kit.py again")
    if "licenses/index.json" not in rows:
        raise SystemExit("openhod_kit has no licences in it")
    try:
        with open(os.path.join(kit, "program", "openhod.json"), encoding="utf-8-sig") as f:
            version = str(json.load(f).get("version"))
    except (OSError, ValueError):
        version = ""   # (a kit without a program: files.json below says so)
    if "-" in version and "--test-build" not in sys.argv:
        raise SystemExit("openhod_kit's OpenHoD is a test build (%s): a release's version.txt says 1.0.0, without -test. For a test "
                         "package: --test-build" % version)
    import utf8_paths
    if not utf8_paths.has(os.path.join(kit, "programs", "rexglue.exe")):
        raise SystemExit("openhod_kit's translator can't work in a folder such as C:\\Users\\Jörg: run tools/recompfork/pc_kit.py again")
    out = os.path.join(files, "openhod_kit")
    for n, (size, sha) in rows.items():
        path = os.path.join(kit, *n.split("/"))
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            data = b""
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit("openhod_kit isn't as it was made (%s): run tools/recompfork/pc_kit.py again" % n)
        to = os.path.join(out, *n.split("/"))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(to, "wb") as f:
            f.write(data)
    shutil.copy2(os.path.join(kit, "files.json"), out)
    return source["commit"]


def no_game_code(top, tree, commit):
    """Stops when a file of the package holds any of the game's translated program (tools/recompfork/pc_clean.py)."""
    if not tree:
        raise SystemExit("--openhod-tree TREE is missing: the OpenHoD checkout openhod_kit was made from, built. The package is compared "
                         "with its translated code, which must never go out")
    r = subprocess.run(["git", "-C", tree, "rev-parse", "HEAD"], capture_output=True, text=True)
    if r.stdout.strip() != commit:
        raise SystemExit("%s is at another commit than openhod_kit was made from (%s)" % (tree, commit))
    if subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "recompfork", "pc_clean.py"), top, "--tree", tree]).returncode:
        raise SystemExit("the package can't go out: the check for the game's translated code failed (above)")


def test_records(files):
    """The records of the old AI engine (tools/enemyrun/traces, 22 MB that only test_aitraces.py reads) in a package: [path]."""
    return sorted(os.path.relpath(os.path.join(d, f), files) for d, _, fs in os.walk(files) for f in fs
                  if os.path.basename(d) == "traces" and os.path.basename(os.path.dirname(d)) == "enemyrun")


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
    """Put Valve's steam_api64.dll (SDK redistributable_bin\\win64) in tools/modloader/steam/, from where
    forkinstall.ship_steam puts it beside an installed OpenHoD. The SDK Access Agreement 1.1(b) allows distributing the redistributable_bin files with our software.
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
        raise SystemExit("steam_api64.dll not found: put steamworks_sdk_165.zip in the repo root (OpenHoD's Steam rooms need it)")
    out = os.path.join(tools, "modloader", "steam")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name), "wb") as f:
        f.write(data)
    with io.open(os.path.join(out, "README.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("steam_api64.dll is Valve's Steamworks SDK redistributable (SDK 1.65), shipped under the Steamworks SDK\n"
                "Access Agreement. OpenHoD gets a copy when it is installed, to play over Steam. It is unchanged.\n")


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
    import utf8_paths
    for d, _, fs in os.walk(os.path.join(tools, "bin")):   # (they open files in the player's folders, whatever those are called)
        for n in fs:
            if n.lower().endswith(".exe"):
                utf8_paths.give(os.path.join(d, n))
    if not os.path.isfile(os.path.join(tools, "bin", "luacheck", "hodluac.exe")):   # (the Lua check at Add: hodlib/luacheck)
        raise SystemExit("the package lacks tools/bin/luacheck/hodluac.exe: run python tools/build_exe.py again")
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    from hodlib import proxyrelease   # (the HoD proxy it ships holds no mod-specific code: HOD_RETIRED_NATHAN, user
    proxyrelease.check_file(os.path.join(tools, "bin", "hodproxy", "dxgi.dll"))   # 2026-12-01)
    ship_steam_dll(tools)   # (OpenHoD's Steam rooms need it; Valve's SDK agreement 1.1(b), user 2026-12-06)
    dana = proxyrelease.dana_files(tools, TOOLS)
    if compiled:   # (the program's own module list, from Nuitka's report: tools/build_exe.py)
        if "modules" not in built:
            raise SystemExit("the compiled program has no module list (built_from.json): run python tools/build_exe.py again")
        dana += proxyrelease.dana_modules(built["modules"])
    if dana:   # (the user's rule, 2026-12-01: no compiled Dana mods in a release)
        raise SystemExit("the package has Dana's ported module code in it: %s%s (tools/build_exe.py LEFT_OUT, TOOL_DIRS "
                         "here)" % (", ".join(dana[:8]), " ..." if len(dana) > 8 else ""))
    from hodlib import danamods   # (Dana's five mods ship with 1.0.0, in format 2, and nothing else of Dana's: the user, 2026-12-27)
    mods_out = os.path.join(tools, "modloader", "mods")
    wrong = danamods.package_problems(mods_out)
    if not wrong:   # (and each is what its folder says: a script changed and not packed)
        wrong = ["%s isn't what tools/modloader/dana/%s says" % (mid, mid) for mid in danamods.MODS if danamods.packed_files(
            os.path.join(mods_out, mid + ".hodmod")) != danamods.folder_files(os.path.join(TOOLS, "modloader", "dana", mid))]
    if wrong:
        raise SystemExit("Dana's mods in the package aren't as they may ship (hodlib/danamods.py; run "
                         "tools/pack_dana_mods.py):\n  " + "\n  ".join(wrong))
    lack = missing_tracked_data(ROOT, tools)
    if lack:   # (a data file the tools read at run time, left out of the package)
        raise SystemExit("the package lacks these tracked data files: %s%s (tools/build_exe.py DATA or DATA_FILES, or "
                         "DATA_SKIP here when it doesn't ship)" % (", ".join(lack[:8]), " ..." if len(lack) > 8 else ""))
    extra = test_records(FILES)
    if extra:
        raise SystemExit("the package has the old AI engine's traces in it, which only our own tests read: %s" % ", ".join(extra[:4]))
    gone = missing_build_inputs(TOOLS, tools)
    if gone:   # (what is compiled on the player's device: a mod needing it could never be turned on)
        raise SystemExit("the package lacks what is compiled on the player's device: %s%s (tools/build_exe.py "
                         "DATA, TOOL_DIRS here)" % (", ".join(gone[:8]), " ..." if len(gone) > 8 else ""))
    commit = openhod_kit(option("--openhod-kit") or KIT, FILES)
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
    os.makedirs(os.path.join(FILES, "examples", "levels", "assets"))
    for f in EXAMPLE_PICTURES:
        shutil.copy2(os.path.join(ROOT, "examples", "levels", "assets", f), os.path.join(FILES, "examples", "levels", "assets"))
    os.makedirs(os.path.join(FILES, "examples", "levels", "music"))
    for f in EXAMPLE_MUSIC:
        shutil.copy2(os.path.join(ROOT, "examples", "levels", "music", f), os.path.join(FILES, "examples", "levels", "music"))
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
    from hodlib import legaltexts, msruntime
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
    legaltexts.copy(ROOT, OUT)
    shutil.copy2(FIX_ONLINE, OUT)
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
    ship_docs(OUT)
    stale = examples_without_builds(os.path.join(OUT, "examples"))
    if stale:
        raise SystemExit("these example .hodmod files have no \"builds\" list, so the Mod Loader refuses them: %s "
                         "(pack them again with examples/wasm/pack_hodmod.py)" % ", ".join(stale))
    import leakcheck   # (nothing that ships may name this PC's user folder: notes, logs, debug paths in a DLL or exe)
    msis = [f for _, _, fs in os.walk(OUT) for f in fs if f.lower().endswith(".msi")]
    brought = [os.path.relpath(os.path.join(d, f), OUT) for d, _, fs in os.walk(OUT) for f in fs if msruntime.THEIRS.match(f)]
    brought = [p for p in brought if p.replace(os.sep, "/") not in PYTHONS]
    if brought:   # (Microsoft's C++ runtime: the player installs it, user 2026-12-27)
        raise SystemExit("the package carries files of Microsoft's C++ runtime: %s" % ", ".join(brought))
    if msis:   # (no driver installer in a package: the ViGEmBus driver is the player's own install, user 2026-12-06)
        raise SystemExit("the package carries a driver installer: %s" % ", ".join(msis))
    leaks = leakcheck.scan([OUT])
    if leaks:
        raise SystemExit("these packaged files name your user folder; fix them before releasing:\n  " +
                         "\n  ".join(os.path.relpath(p, OUT) for p in leaks))
    import usernames
    named = usernames.scan([OUT])
    if named:
        raise SystemExit("these packaged files hold an account user name (usernames.py):\n  " +
                         "\n  ".join(os.path.relpath(p, OUT) for p in named))
    try:
        no_game_code(OUT, option("--openhod-tree"), commit)
    except BaseException:   # (make_github_release.py takes what lies there)
        shutil.rmtree(OUT)
        raise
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
