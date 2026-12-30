"""One command that runs every offline test of the tools, side by side, and prints a pass/fail list.

  .venv/Scripts/python.exe -I tools/run_all_tests.py                  everything, 3 at a time
  .venv/Scripts/python.exe -I tools/run_all_tests.py hodlib kits      only groups / tests whose name contains a word
  options: --list            show the tests (and the ones it does not run, with the reason) and exit
           -j N              N tests at a time (default 3: this PC is shared, and compilers need memory)
           --timeout SECONDS per test (default 600; the browser parts and builds get more)
           --shards N        the headless Edge suites in N parts (default 3; each part has its own copy of the tools)
           --failed          only the tests that failed (or timed out) in the last run
           --quiet-pc        only the tests that need a PC with nothing else running (QUIET), one at a time
           --rest            go on with a run that was stopped: all but the tests that had passed in it
           --old-build       the "old build" group instead: what the tools do for the HarmonyRecomp v0.6.0 game, on the tests'
                             reference copy of it (OLD_BUILD below). Not part of the normal run, which checks OpenHoD
           --no-browser      skip the headless Edge suites (tools/run_suites.py)
           --no-harness      skip the behaviour engine's C++ suites (tools/hodproxy/tests/harness, built with clang)
           -v                also print the last lines of every failing test

Groups: py-* (test_*.py and *_test.py files, each its own process), hodsense, selftest (scripts with --selftest), check
(generators with --check: is the written file what the generator makes now?), scratch (hodlib.scratch.selftest, one job per
test), drawing, cpp (tools/hodproxy/test_*.cpp that no Python test builds), offline (mods in the real engine against a mock game), harness (build + run of each engine suite,
the OpenHoD forms too when an OpenHoD checkout is there: HOD_FORK_TREE, else recomps/hodfork/HarmonyRecomp-sdk), browser.

Every test gets its own TEMP folder. Tests that write to the same place in the checkout carry a lock (LOCKS) and never
run together; a test that needs another's output (a build, projects/suite_ch1.json) waits for it. A hung test is killed by
its own PID with its children: TIMEOUT. Nothing here starts a game or a driver.
Each test's full output: work/all_tests/log/<test>.txt. The list: work/all_tests_report.txt. Run times are kept
(work/all_tests/times.json): the longest tests start first.
A test that is not run (NOT_RUN: needs a game, a quiet PC, ...) is named with its reason. A file that looks like a test
and is in no list shows as UNLISTED, which counts as a failure: add it to a group, NOT_RUN or HELPERS.
At the end: what failed, what was skipped and why, what the run does not start and why. In a git worktree the same command
does: the folders that are not in git are joined from the main checkout for the run (tools/worktree_data.py) and taken off again,
also those joined by hand.
The tests work on their own game (hodlib/gamefiles.py), never on the one paths.json names.

Exit code 1 when anything is FAIL, TIMEOUT or UNLISTED. Don't run two of these at once in one checkout.
"""
import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import worktree_data  # noqa: E402
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")   # (main: this Python where there is none)
REPORT = os.path.join(ROOT, "work", "all_tests_report.txt")
OUT = os.path.join(ROOT, "work", "all_tests")
TIMES = os.path.join(OUT, "times.json")
HARNESS = os.path.join(HERE, "hodproxy", "tests", "harness")
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")

# covered by tools/run_suites.py already (its py: suites): not run twice
IN_BROWSER_RUN = {"test_modview_page.py", "test_charviewer_page.py", "test_artbrowser_page.py", "test_charbuild_page.py"}

# tests this runner names but does not start: path (or folder/) -> (what it needs, why)
NOT_RUN = {
    "tools/hodproxy/tests/harness/bh_boot.py": ("a game", "boot check of a proxy build in a running game"),
    "tools/hodproxy/tests/harness/bh_proof.py": ("a game", "stages and starts the proof mods in a game copy"),
    "tools/hodproxy/tests/harness/bh_stage.py": ("a game", "plays into a stage"),
    "tools/hodproxy/behaviour/proof/proof-bench/game/stage_bench.py": ("a game", "the proof-bench mods in a game copy"),
    "tools/recompfork/sdk_game_check.py": ("a game", "OpenHoD's boot check after an SDK update"),
    "tools/hodproxy/behaviour/proof/proof-bench/offline/compare.py": ("a quiet PC", "compares frame times of Lua and WASM"),
    "tools/hodproxy/tests/harness/bench_overlay/bench.lua": ("a quiet PC", "times the overlay's drawing"),
    "tools/recompfork/test_android_build.py": ("the Android emulator", "compiles one of the game's DLLs in an app; its usage says how"),
    "tools/recompfork/test_android_packages.py": ("the Android emulator", "the app's own-files screens; its usage says how"),
    "tools/recompfork/test_android_mods.py": ("the Android emulator", "characters, script enemies and DLC in the app; its usage says how"),
    "tools/recompfork/test_android_release.py": ("an arm64 build", "the app for everybody, packed and taken apart; its usage says how"),
    "tools/recompfork/test_phone_code.py": ("an arm64 build", "the game's program made with the app's kit; its usage says how"),
    "tools/recompfork/test_phone_update.py": ("two arm64 builds", "an update of the app compiles only what changed; its usage says how"),
    "tools/recompfork/test_phone_characters.py": ("an arm64 build", "new characters built with the app's kit; its usage says how"),
    "tools/recompfork/test_pc_game.py": ("a build and its kit", "a whole game made from the real packages as on a player's PC; its usage says how"),
    "tools/recompfork/test_package_modules.py": ("an unpacked package", "characters and an enemy built by the packaged tools; its usage says how"),
    "tools/recompfork/test_pc_modules.py": ("a build's kit", "the same with the kit alone; its usage says how"),
    "tools/recompfork/test_code_rooms.py": ("Node and --fork", "rooms by code between processes; its usage says how"),
    "tools/recompfork/test_relay_newpass.py": ("no other relay test", "4 minutes in the same build folder as the other relay tests; by hand, one after the other"),
    "tools/recompfork/test_relay_renew.py": ("no other relay test", "the same build folder; by hand"),
    "tools/recompfork/test_relay_rebuild.py": ("no other relay test", "real silences of seconds, in the same build folder as the other relay tests; by hand"),
    "docs/start_here/level_editor_scripts/cxtest.py": ("a game", "extended collision, played in a stage"),
    "docs/start_here/level_editor_scripts/status_check/status_run.py": ("a game", "the status-infliction check"),
}
if not sys.platform.startswith("linux"):
    NOT_RUN["tools/modloader/test_linux_start_game.py"] = ("Linux", "starts a stand-in game there; test_linux_start.py runs everywhere")
# tests that check real milliseconds: they fail on a loaded PC with nothing wrong. Run with --quiet-pc and nothing else open
QUIET = {"run test_bh_waits": "lock waits bounded to 20 ms", "hodsense --selftest record": "records 30 pictures a second, none dropped"}
# The "old build" group (--old-build): what the tools do for the HarmonyRecomp v0.6.0 build, which OpenHoD comes from and which this PC no
# longer uses. It runs with HOD_TEST_OLD_BUILD=1 (hodlib/gamefiles.py TEST_EXE, OLD_EXE) on the reference copy in recomps/gamefiles.
# True: the test has nothing for OpenHoD and is in this group only; False: the normal run has it too, with OpenHoD's rules.
OLD_BUILD = {
    "tools/hodproxy/test_collshapes.py": (True, "the HoD proxy's collision code against the old exe"),
    "tools/hodproxy/test_modsites.py": (True, "the HoD proxy's places in the old build's DLLs"),
    "tools/hodlib/test_stagelist.py": (True, "the HoD proxy's 99-chapter list, patched into the old exe"),
    "docs/start_here/sound_memory/confirm_test.py": (True, "sound-heap's code patches: the check after the start"),
    "docs/start_here/sound_memory/late_test.py": (True, "sound-heap's code patches: in time or too late"),
    "scratch m5shoot": (True, "a guest address for an enemy's projectile module; OpenHoD's need none"),
    "scratch codegen": (True, "M1's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch package": (True, "M1's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch m2codegen": (True, "M2's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch m3codegen": (True, "M3's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch m3package": (True, "M3's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch s1own": (True, "M1's modules, compiled for the old builds; OpenHoD's enemies are scripts"),
    "scratch m4model": (False, "guest addresses of enemies made from scratch"),
    "scratch m4package": (False, "case-flipped record names"),
    "tools/hodlib/test_behaviourmod.py": (False, "a script mod that names the old build"),
    "tools/hodlib/test_ce_packages.py": (False, "packages by case flips"),
    "tools/hodlib/test_collshapes.py": (False, "what a format 2 mod is told there"),
    "tools/hodlib/test_copy_sprites.py": (False, "copies beside the official enemy"),
    "tools/hodlib/test_cotm_enemies_mod.py": (False, "the CotM enemies' build and status there"),
    "tools/hodlib/test_enemy_any_address.py": (False, "fixed guest addresses"),
    "tools/hodlib/test_filetable.py": (False, "sound-heap's file table writes against the old exe"),
    "tools/hodlib/test_glyphs.py": (False, "glyphs.hodmod, which patches the old build's code"),
    "tools/hodlib/test_mod2check.py": (False, "the answers for the old build"),
    "tools/hodlib/test_mod_enemies.py": (False, "at most 5 copies and 10 enemies, case-flipped names"),
    "tools/hodlib/test_modcheck.py": (False, "features only the HoD proxy has"),
    "tools/hodlib/test_module_func_map.py": (False, "functions found in the old build's DLLs"),
    "tools/hodlib/test_musiczones.py": (False, "at most 64 zones"),
    "tools/hodlib/test_quick_variants.py": (False, "a guest address of its own"),
    "tools/hodlib/test_stagetime.py": (False, "the format 1 time limit"),
    "tools/hodlib/test_survivalarena.py": (False, "the format 1 Survival arena"),
    "tools/modloader/test_charslots.py": (False, "seats in card-icon, a part of the HoD proxy"),
    "tools/modloader/test_itemslots.py": (False, "item mods through the HoD proxy"),
    "tools/modloader/test_kinds.py": (False, "at most 1024 patrol paths, 255 shapes"),
    "tools/modloader/test_play_start.py": (False, "mods through the HoD proxy's redirects"),
    "tools/modloader/test_seatless_start.py": (False, "script mods that name the old build"),
}
OLD_BUILD.update({"edge " + n: (False, why) for n, why in {
    "enemymaker": "guest addresses for clones", "enemylib": "a built clone of the old build", "features": "200 enemies a level",
    "gates": "switch groups up to 255", "musiczones": "at most 64 zones", "paths": "at most 512 enemies on paths",
    "shapes": "at most 16 shapes a room", "slopeline": "at most 16 shapes a room"}.items()})
# files whose name looks like a test and that are parts, makers or drivers of one
HELPERS = {
    "tools/run_all_tests.py", "tools/run_suites.py", "tools/hodlib/modtest.py", "tools/hodlib/testmods2.py",
    "tools/hodlib/testskills.py", "tools/hodsense/hs_testcmd.py", "tools/charhost/make_test_character.py",
    "tools/make_test_level.py", "tools/make_test_shot_mod.py", "tools/make_test_wasm_enemy_mod.py",
    "tools/hodproxy/tests/harness/cellheight_test/make_cellheight_test.py",
    "tools/hodproxy/tests/harness/hitfilter_test/make_hitfilter_test.py",
    "tools/hodproxy/tests/harness/shotpath_test/make_shotpath_test.py",
    "docs/start_here/enemy_maker_scripts/m5_test_enemies.py", "docs/start_here/music_pack_tools/edit_test_packs.py",
}
# scripts with a built-in self-test: script -> arguments
SELFTESTS = {
    "tools/hodlib/hotreload.py": ["--selftest"], "tools/guards/block_shared_index_git.py": ["--selftest"],
    "tools/guards/context_guard.py": ["--selftest"], "tools/hodsense/levelkit.py": ["--selftest"],
    "tools/hodsense/ctrlmem.py": ["--selftest"], "tools/hodsense/hs_feed.py": ["--selftest"], "tools/hodsense/hs_fps.py": ["--selftest"],
    "tools/hodproxy/find_tu2_sigs.py": ["--selftest"], "tools/recompfork/fixedstep_scan.py": ["--selftest"],
    "tools/recompfork/shader_seed.py": ["--self-test"], "tools/editor/static/tests/own_level_shape.py": [],
}
# generators that compare what they would write with what is there
CHECKS = ["tools/docs_ai_reference.py", "tools/enemyai/gen_fly_box.py", "tools/hodlib/gen_game_names.py",
          "tools/hodlib/gen_game_texts.py", "tools/hodlib/gen_hod_names.py", "tools/hodlib/luals_gen.py",
          "tools/hodproxy/gen_charhost.py", "tools/hodproxy/gen_charhost_borrow.py",
          "tools/hodproxy/gen_charhost_groups.py", "tools/hodproxy/gen_enemy_templates.py",
          "tools/hodproxy/gen_ovl_fonts.py", "tools/hodproxy/find_tu2_sigs.py"]
# C++ tests with no Python test of their own: file -> extra compiler arguments (each file's first lines say the same)
CPP = {"test_artfind": ["-DUNICODE", "-D_UNICODE"], "test_gameport": ["-lws2_32"], "test_instance": ["-fms-runtime-lib=dll", "-lole32", "-luser32"],
       "test_modlines": [], "test_padbox": [], "test_roster": []}
# the engine suites: build_<name>.cmd makes out\<exe>.exe. "lua" and "wasm" first: the others link their objects.
ENGINE = ["core", "lua", "wasm", "loader", "api", "data", "timers", "state", "debug", "events", "deferred", "rules", "budget",
          "game", "store", "char", "fields_golden", "timing", "art", "castfire", "hubguest", "hubparts", "pure", "waits", "panel",
          "soundlang", "hurtself", "martial", "parity", "aottest", "screenfit", "soundfind", "strike_step"]
ENGINE = {n: ["test_bh_" + n] for n in ENGINE}
ENGINE.update({n: ["test_" + n] for n in ("bcxkeep", "dlcreuse", "dlcspr", "dra3walk", "drapick", "lastrects", "roomscope",
                                         "entry_notes", "charhost", "widemap")})
ENGINE.update({"ovl": ["test_ovl_raster", "test_ovl_d3d12", "test_ovl_font"],
               "enemysync": ["test_enemysync", "test_enemysync_fork"], "art": ["test_bh_art", "test_bh_art_fork"], "fuzz": ["fuzz_precheck"]})
for _n in sorted(os.listdir(HARNESS)) if os.path.isdir(HARNESS) else []:   # (a new suite: build_<name>.cmd beside test_bh_<name>.cpp)
    _m = re.match(r"build_(\w+)\.cmd$", _n)
    for _e in ("test_bh_", "test_") if _m and _m.group(1) not in ENGINE and _m.group(1) != "charhost_fork" else ():
        if os.path.isfile(os.path.join(HARNESS, _e + _m.group(1) + ".cpp")):
            ENGINE[_m.group(1)] = [_e + _m.group(1)]
            break
FORK_SUITES = ["loader", "events", "game", "api1", "values", "manymods", "enemyscript"]   # (build_fork.cmd, run_fork.py)

# mods run in the real engine against a mock game
OFFLINE = ["tools/charhost/moves/offline/engine.cmd",
           "tools/hodproxy/behaviour/proof/proof-cotm-enemies/offline/engine.cmd",
           "tools/hodproxy/behaviour/proof/proof-familiars/offline/engine.cmd",
           "tools/hodproxy/behaviour/proof/proof-nathan-host/offline/engine.cmd",
           "tools/hodproxy/behaviour/proof/proof-nathan-host/offline/run.cmd"]

# tests that work for minutes (100 mods and the like): seconds before one counts as hung on a busy PC
LONG = {"tools/modloader/test_char_mods_100.py": 3600, "tools/modloader/test_skill_mods_100.py": 3600,
        "tools/modloader/test_mods2_start.py": 2400, "tools/modloader/test_settings_hash.py": 2400,
        "tools/hodlib/test_wasminject.py": 3600, "tools/modloader/test_phone_content.py": 2400,
        "tools/hodlib/test_enemyimport.py": 2400, "tools/modloader/test_phone_games.py": 2400,
        "tools/hodlib/test_import_window.py": 1800}
# tests of many enemies, run side by side in parts (HOD_PART=1/4 ..): file -> (parts, the tests that take a part; the first part runs all others too)
PARTS = {"tools/hodlib/test_enemyimport.py": (4, ["TheDsRom.test_every_enemy_of_the_book_imports", "TheRom.test_every_enemy_of_the_book_imports"])}
# tests that hold many mods or whole packages in memory: one at a time
BIG = {n for n in LONG if "wasminject" not in n and "phone_content" not in n} | {"tools/hodlib/test_enemy_any_address.py", "tools/modloader/test_mods2_package.py", "tools/modloader/test_mods2_saves.py",
                   "tools/modloader/test_script_limit.py"}

# tests that write to the same place in the checkout: never at the same time (test name -> locks)
LOCKS = {}


class Suite:
    def __init__(self, group, name, cmd, cwd=ROOT, timeout=None, after=(), locks=(), env=None, func=None, isolated=False):
        self.group, self.name, self.cmd, self.cwd, self.timeout = group, name, cmd, cwd, timeout
        self.after, self.locks, self.env, self.func = set(after), set(locks) | set(LOCKS.get(name, ())) | ({"big"} if name in BIG else set()), env or {}, func
        self.isolated = isolated
        self.status, self.secs, self.tail, self.note, self.rows = "?", 0.0, "", "", None


def bat(*args):
    """A .cmd with arguments as cmd.exe wants it: paths quoted, the whole quoted once more (/s takes only that pair off). A
    plain word stays bare: the .cmd compares it."""
    return 'cmd /d /s /c "%s"' % " ".join(a if re.fullmatch(r"[\w.-]+", a) else '"%s"' % a for a in args)


def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


def py_cmd(path):
    """A test file runs as a script; a unittest file with no __main__ guard goes through unittest discovery."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            src = f.read()
    except OSError:
        src = ""
    if "__main__" not in src and "unittest" in src:
        return [PY, "-X", "utf8", "-m", "unittest", "discover", "-s", os.path.dirname(path), "-p", os.path.basename(path)]
    return [PY, "-X", "utf8", path]


def test_files():
    """Every file under tools/, examples/ and docs/start_here/ whose name looks like a test (committed or new)."""
    pat = re.compile(r"(^|/)(test_[^/]*|[^/]*_tests?|[^/]*selftest[^/]*|bench|stage_bench|bh_boot|bh_proof|bh_stage|sdk_game_check|"
                     r"status_run|cxtest|testskills|testmods2|modtest|hs_testcmd|run_suites|run_all_tests)\.(py|cpp|sh|lua)$")
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard", "tools", "examples",
                            "docs/start_here"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
        names = r.stdout.splitlines() if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        names = []
    if not names:   # (no git: walk)
        for top in ("tools", "examples", os.path.join("docs", "start_here")):
            for d, _, fs in os.walk(os.path.join(ROOT, top)):
                names += [rel(os.path.join(d, f)) for f in fs]
    return sorted(n for n in set(names) if pat.search(n) and os.path.isfile(os.path.join(ROOT, n)))


def reads_suite_level(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "suite_ch1" in f.read()
    except OSError:
        return False


def scratch_tests():
    """The names hodlib.scratch.selftest knows: its TESTS list and those of the selftest_*.py modules (read, not run)."""
    out = []
    d = os.path.join(HERE, "hodlib", "scratch")
    for f in sorted(n for n in os.listdir(d) if n.startswith("selftest") and n.endswith(".py")):
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TESTS" for t in node.targets):
                out += [n for n in ast.literal_eval(node.value) if n not in out]
    return out


def fork_tree():
    for p in (os.environ.get("HOD_FORK_TREE"), os.path.join(ROOT, "recomps", "hodfork", "HarmonyRecomp-sdk")):
        if p and os.path.isfile(os.path.join(p, "src", "hod", "behaviour", "bh_itemext.h")):
            return os.path.abspath(p)
    return None


def harness_suites():
    out = []
    b = lambda n: "build " + n   # noqa: E731
    fork = fork_tree()

    def text(name, seen):   # (a suite's source and the harness files it includes)
        p = os.path.join(HARNESS, name)
        if name in seen or not os.path.isfile(p):
            return ""
        seen.add(name)
        with open(p, encoding="utf-8", errors="replace") as f:
            s = f.read()
        return s + "".join(text(i, seen) for i in re.findall(r'#include "([\w.]+)"', s))

    made = {}
    for n in ENGINE:
        with open(os.path.join(HARNESS, "build_%s.cmd" % n), encoding="utf-8", errors="replace") as f:
            made[n] = set(re.findall(r"out\\(\w+\.(?:wasm|inc|h))", f.read()))
    base = {b("lua"), b("wasm")}
    for n, exes in ENGINE.items():
        arg = [fork] if n == "fields_golden" and fork else []
        out.append(Suite("harness", b(n), bat(os.path.join(HARNESS, "build_%s.cmd" % n), *arg), HARNESS, 1200,
                         after=() if n in ("lua", "wasm") else base, locks=made[n]))
    out.append(Suite("harness", b("prep"), bat(os.path.join(HARNESS, "build_prep.cmd")), HARNESS, 1200))
    # the player modules' images and code words test_charhost reads (the player's own game code: made here, never committed)
    img = "make the character images"
    out.append(Suite("harness", img, [PY, "-X", "utf8", "-I", os.path.join(HARNESS, "make_images.py")], HARNESS))
    out.append(Suite("harness", "make test_tu2_words.h", [PY, "-X", "utf8", "-I", os.path.join(HERE, "hodproxy", "find_tu2_sigs.py"), "--words",
                                                         os.path.join(HARNESS, "out", "test_tu2_words.h")], HARNESS))
    next(s for s in out if s.name == b("charhost")).after |= {img, "make test_tu2_words.h"}
    rod = "make shield-rod.dat"   # (what test_bh_game plays the Shield Rod mod with)
    out.append(Suite("harness", rod, [PY, "-X", "utf8", "-I", os.path.join(HARNESS, "make_shield_rod.py")], HARNESS))
    builds = {s.name for s in out}
    for n, exes in ENGINE.items():
        for e in exes + (["fields_golden_fork"] if n == "fields_golden" and fork else []):
            src = text(e + ".cpp", set())
            out.append(Suite("harness", "run " + e, [os.path.join(HARNESS, "out", e + ".exe")], HARNESS, 600, after=builds,
                             locks=set(re.findall(r"out[/\\]+(\w+_tmp|soundlang)\b", src))))
            out[-1].needs_build = b(n)
    next(s for s in out if s.name == "run test_bh_game").after |= {rod}
    engine_runs = {s.name for s in out}   # (build_fork.cmd writes modules the engine suites read: after them)
    if not fork:
        for n in ["run_fork.py " + s for s in FORK_SUITES] + ["run test_charhost_fork", "run fields_golden_fork"]:
            s = Suite("harness", n, None)
            s.status, s.tail = "SKIP", "SKIP: needs an OpenHoD checkout (HOD_FORK_TREE, else recomps/hodfork/HarmonyRecomp-sdk)"
            out.append(s)
    else:
        for s in FORK_SUITES:   # (the first builds the Lua and wasm3 objects the others link)
            out.append(Suite("harness", b("fork " + s), bat(os.path.join(HARNESS, "build_fork.cmd"), fork, s), HARNESS, 1200,
                             after=[b("fork " + FORK_SUITES[0])] if s != FORK_SUITES[0] else engine_runs, locks={"fork build"}))
        fb = {b("fork " + s) for s in FORK_SUITES}
        for s in FORK_SUITES:
            out.append(Suite("harness", "run_fork.py " + s, [PY, "-X", "utf8", "-I", os.path.join(HARNESS, "run_fork.py"), s],
                             HARNESS, 1300, after=fb, locks={"loader_tmp"}))
            out[-1].needs_build = b("fork " + s)
        out.append(Suite("harness", b("charhost_fork"), bat(os.path.join(HARNESS, "build_charhost_fork.cmd"), fork), HARNESS,
                         1200, after=[b("charhost")]))
        out.append(Suite("harness", "run test_charhost_fork", [os.path.join(HARNESS, "out", "test_charhost_fork.exe")], HARNESS,
                         600, after=[b("charhost_fork"), "run test_charhost"]))
        out[-1].needs_build = b("charhost_fork")
    return out


def collect(opts):
    out, seen, unlisted = [], set(), []
    files = test_files()
    level = "make projects/suite_ch1.json"
    if not opts["no_browser"]:
        out.append(Suite("browser", level, [PY, "-X", "utf8", "-I", os.path.join(HERE, "run_suites.py"), "--make-level"], timeout=600))
    groups = (("tools/hodlib/", "py-hodlib"), ("tools/modloader/", "py-modloader"), ("tools/charhost/", "py-charhost"),
              ("tools/hodsense/", "hodsense"), ("tools/enemyai/", "py-enemyai"), ("tools/recompfork/", "py-recompfork"),
              ("examples/draw_helpers/", "drawing"))
    isolated = ("tools/hodsense/", "tools/recompfork/", "examples/draw_helpers/", "tools/test_")
    scratch = [f for f in files if f.startswith("tools/hodlib/scratch/")]
    built_by_py = {}   # a .cpp a Python test names is that test's part
    for f in files:
        if f.endswith(".py"):
            with open(os.path.join(ROOT, f), encoding="utf-8", errors="replace") as fh:
                for c in re.findall(r"\b(\w+)\.cpp\b", fh.read()):
                    built_by_py[c] = f
    harness = [] if opts["no_harness"] else harness_suites()
    in_harness = {e for v in ENGINE.values() for e in v} | {"test_bh_" + s for s in FORK_SUITES} | {"test_bh_inject", "test_charhost_fork"}
    for f in files:
        name, path = os.path.basename(f), os.path.join(ROOT, f)
        if f in HELPERS or f in NOT_RUN or f in scratch or name in IN_BROWSER_RUN or f in SELFTESTS:
            continue
        if f.endswith(".py"):
            group = next((g for d, g in groups if f.startswith(d)), "py-other")
            cmd = py_cmd(path)
            if f.startswith(isolated):
                cmd.insert(1, "-I")
            s = Suite(group, f, cmd, after=[level] if reads_suite_level(path) and not opts["no_browser"] else ())
            if name == "test_wasminject.py":
                s.after.add("build prep")
                s.needs_build = "build prep"
            if name == "test_wasmcheck.py":   # (reads the harness's modules as seeds: not while they are written)
                s.after |= {h.name for h in harness if h.name.startswith("build ")}
            out.append(s)
            if f in PARTS:
                n, tests = PARTS[f]
                s.env, s.timeout = {"HOD_PART": "1/%d" % n}, 1800
                out += [Suite(group, "%s, part %d of %d" % (f, k, n), cmd + tests, timeout=1800, env={"HOD_PART": "%d/%d" % (k, n)}) for k in range(2, n + 1)]
        elif f.endswith(".sh"):
            out.append(Suite("py-recompfork", f, ["bash", f]))
        elif os.path.dirname(f) + "/engine.cmd" in OFFLINE or f == "tools/hodproxy/behaviour/proof/proof-bench/offline/engine_test.cpp":
            continue   # (built and run by the .cmd beside it; proof-bench's is NOT_RUN's compare.py)
        elif f.endswith(".cpp"):
            stem = name[:-4]
            if stem in CPP:
                out.append(Suite("cpp", f, None, func=run_cpp))
            elif stem not in in_harness and stem not in built_by_py and name[:-4].replace("test_bh_", "test_") not in in_harness:
                unlisted.append(f)
        elif f.endswith(".lua"):
            unlisted.append(f)
    for f in OFFLINE:
        if not os.path.isfile(os.path.join(ROOT, f)):
            continue   # (the public source has no trials made from Dana's mods)
        out.append(Suite("offline", f, bat(os.path.join(ROOT, f.replace("/", os.sep))), timeout=1200))
    for t in scratch_tests():
        out.append(Suite("scratch", "scratch " + t, [PY, "-X", "utf8", "-m", "hodlib.scratch.selftest", t], HERE, 1200))
    hs = os.path.join(HERE, "hodsense", "hodsense.py")
    parts = ["sense"]
    with open(hs, encoding="utf-8") as f:
        src = f.read()
    parts += re.findall(r'"(\w+)": "hs_\w+"', src[src.index("PARTS = {"):src.index("SELFTEST_ALIAS")])
    parts += re.findall(r'^PARTS\["(\w+)"\]', src, re.M)
    for p in parts:
        out.append(Suite("hodsense", "hodsense --selftest " + p, [PY, "-X", "utf8", "-I", hs, "--selftest", p], os.path.dirname(hs)))
    out.append(Suite("hodsense", "hodsense run --check (kits)", [PY, "-X", "utf8", "-I", hs, "run", "--check"], os.path.dirname(hs)))
    for f, args in SELFTESTS.items():
        if os.path.isfile(os.path.join(ROOT, f)):
            out.append(Suite("selftest", " ".join([f] + args), [PY, "-X", "utf8", "-I", os.path.join(ROOT, f)] + args))
    for f in CHECKS:
        if os.path.isfile(os.path.join(ROOT, f)):
            out.append(Suite("check", f + " --check", [PY, "-X", "utf8", "-I", os.path.join(ROOT, f), "--check"]))
    if harness:   # (it compares with what the API suite writes: out/hod_names.txt)
        s = next(s for s in out if s.name.startswith("tools/hodlib/gen_hod_names.py"))
        s.after.add("run test_bh_api")
        s.needs_build = "run test_bh_api"
    out += harness
    if not opts["no_browser"]:
        for k in range(opts["shards"]):
            s = Suite("browser", "Edge suites, part %d of %d" % (k + 1, opts["shards"]), None, timeout=3600, after=[level], func=run_shard)
            s.part = k
            out.append(s)
    for f in unlisted:
        s = Suite("unlisted", f, None)
        s.status, s.tail = "UNLISTED", "no group, NOT_RUN or HELPERS entry in tools/run_all_tests.py names this file"
        out.append(s)
    names = [s.name for s in out]
    assert len(names) == len(set(names)), [n for n in names if names.count(n) > 1]
    return out


# ------------------------------------------------------------------------------------------------ running one test

def kill_tree(p):
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=60)   # own PID + children
    except Exception:
        p.kill()


def rm_tree(path):
    """Removes a folder this runner made. A junction in it is taken off, never followed."""
    if not os.path.lexists(path):
        return
    for d, dirs, _ in os.walk(path):
        for n in list(dirs):
            p = os.path.join(d, n)
            if os.path.isjunction(p) or os.path.islink(p):
                dirs.remove(n)
                os.rmdir(p) if os.path.isjunction(p) else os.unlink(p)

    def again(fn, p, _exc):   # (a read-only file of a throwaway git repo)
        try:
            os.chmod(p, stat.S_IWRITE)
            fn(p)
        except OSError:
            pass
    shutil.rmtree(path, onexc=again)


def execute(s, cmd, cwd, limit, env):
    """-> (exit code or None when killed, output)"""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
    try:
        data, _ = p.communicate(timeout=limit)
        return p.returncode, data.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        kill_tree(p)
        try:
            data, _ = p.communicate(timeout=30)
        except Exception:
            data = b""
        return None, data.decode("utf-8", "replace") + "\n[killed after %d s]" % limit


def run_cpp(s, env, limit):
    """A stand-alone C++ test: built into its TEMP folder and run."""
    stem = os.path.basename(s.name)[:-4]
    exe = os.path.join(env["TEMP"], stem + ".exe")
    if not os.path.isfile(CLANG):
        return 0, "SKIP: needs toolchain/clang+llvm-20.1.8"
    code, text = execute(s, 'cmd /d /s /c "call "%s" && %s"' % (os.path.join(HERE, "vsenv.cmd"), subprocess.list2cmdline(
        [CLANG, "-std=c++20", "-O1", "-fuse-ld=lld", "-Wall", "-D_CRT_SECURE_NO_WARNINGS", "-I", os.path.join(HERE, "hodproxy"),
         os.path.join(ROOT, s.name), "-o", exe] + CPP[stem])), ROOT, limit, env)
    if code != 0:
        return code if code is None else 1, "BUILD FAILED\n" + text
    code, out = execute(s, [exe], ROOT, limit, env)
    return code, text + out


SHARD_LINKS = [".venv", "game", "external", "library", "toolchain/clang+llvm-20.1.8-x86_64-pc-windows-msvc", "toolchain/ffmpeg",
               "tools/bin", "tools/ffmpeg", "recomps/gamefiles"]


def make_shard(d, old=False):
    """A copy of the checkout's own files (the suites write to projects/, tilesets/, work/) with the big folders joined."""
    import _winapi
    rm_tree(d)
    r = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard", "tools", "examples", "projects", "tilesets",
                        "toolchain", "docs/research", "docs/start_here/enemy_maker_scripts"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    files = r.stdout.splitlines() + ["projects/suite_ch1.json", "CHANGELOG.md", "README.md",
                                     "examples/CVHD Blue Custom Music Pack 1 V2.zip"]
    for f in dict.fromkeys(files):
        a, b = os.path.join(ROOT, f), os.path.join(d, f)
        if os.path.isfile(a):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(a, b)
    for n in SHARD_LINKS:
        a, b = os.path.realpath(os.path.join(ROOT, n)), os.path.join(d, n)
        if os.path.isdir(a) and not os.path.lexists(b):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            _winapi.CreateJunction(a, b)
    test_paths(d, os.path.join(d, "paths.json"), os.path.join(d, "work", "game_user"), old)


def test_paths(d, dst, content, old=False):
    """Writes the paths.json `dst` for the tools in `d`: the tests' own game (hodlib/gamefiles.py; old: its reference copy of the
    old build) with `content` as its content folder, the official DLC joined into it. Tests install levels and
    mods: never into the player's game, which the checkout's paths.json names. -> whether the tests' game is here."""
    import _winapi
    game = os.path.join(d, "recomps", "gamefiles")
    if not os.path.isfile(os.path.join(game, "harmonyrecomp.exe")):   # (not on this PC: what the tools find by themselves)
        return False
    packages = os.path.join("0000000000000000", "58410A7A", "00000002")
    a, b = os.path.realpath(os.path.join(game, "user", packages)), os.path.join(content, packages)
    os.makedirs(b, exist_ok=True)
    for n in os.listdir(a):
        if not os.path.lexists(os.path.join(b, n)):
            _winapi.CreateJunction(os.path.join(a, n), os.path.join(b, n))
    heads = os.path.join("0000000000000000", "58410A7A", "Headers")   # (a level's own header is made from one of these)
    if os.path.isdir(os.path.join(game, "user", heads)):
        shutil.copytree(os.path.join(game, "user", heads), os.path.join(content, heads), dirs_exist_ok=True)
    exe = os.path.join(game, *(("stock_v060", "game") if old else ()), "harmonyrecomp.exe")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump({"exe": exe, "game_data": os.path.join(game, "assets"),
                   "content_root": content}, f, indent=1)
    return True


def run_shard(s, env, limit):
    """One part of the headless Edge suites, in its own copy of the tools; each suite is a row of its own."""
    d = os.path.join(OUT, "part%d" % (s.part + 1))
    try:
        make_shard(d, s.old)
    except Exception as e:  # noqa: BLE001
        s.rows = [Suite("browser", "edge " + n, None) for n in s.suites]
        for r in s.rows:
            r.status, r.tail = "FAIL", "its copy of the tools could not be made: %s: %s" % (type(e).__name__, e)
        return 1, s.rows[0].tail if s.rows else str(e)
    env = {k: v for k, v in env.items() if k != "HOD_PATHS_JSON"}   # (the copy has its own)
    code, text = execute(s, [PY, "-X", "utf8", "-I", os.path.join(d, "tools", "run_suites.py"), "--only", ",".join(s.suites)], d, limit, env)
    rows, cur = {}, None
    for ln in text.splitlines():
        m = re.match(r"^(PASS|FAIL|ERROR|TIMEOUT|SKIP)\s+(\S+)\s+(.*?)(?:\s+\((\d+)s\))?$", ln)
        if m and m.group(2) in s.suites:
            cur = Suite("browser", "edge " + m.group(2), None)
            cur.status, cur.tail, cur.secs = {"ERROR": "FAIL"}.get(m.group(1), m.group(1)), ln, float(m.group(4) or 0)
            rows[m.group(2)] = cur
        elif cur is not None and ln.startswith(" "):
            cur.tail += "\n" + ln
        else:
            cur = None
    for n in s.suites:
        if n not in rows:   # (the run ended before it: never silently missing)
            rows[n] = Suite("browser", "edge " + n, None)
            rows[n].status, rows[n].tail = "TIMEOUT" if code is None else "FAIL", "no result line in part %d's output" % (s.part + 1)
    s.rows = list(rows.values())
    if code != 0 and not any(r.status in ("FAIL", "TIMEOUT") for r in s.rows):   # (it failed outside its suites: none counts)
        for r in s.rows:
            r.status, r.tail = "FAIL", r.tail + "\n[part %d ended with code %s, see its log]" % (s.part + 1, code)
    try:
        rm_tree(d)
    except OSError as e:
        text += "\n(could not remove %s: %s)" % (d, e)
    return code, text


CRASHED = re.compile(r"(linker|clang frontend) command failed due to signal|LLVM ERROR: out of memory", re.I)


def run_one(s, k, default_timeout, tmp_root, by_name):
    t0 = time.time()
    need = by_name.get(getattr(s, "needs_build", None))
    tmp = os.path.join(tmp_root, "%03d" % k)
    os.makedirs(tmp, exist_ok=True)
    env = dict(os.environ, HOD_TEST_GAME_LIBRARY=os.path.join(tmp, "your_games"), PYTHONIOENCODING="utf-8", PYTHONPATH=HERE, TEMP=tmp, TMP=tmp, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
               **s.env)
    env.setdefault("HOD_ROOM_SERVER", "http://127.0.0.1:9")   # (no test asks the players' room server)
    limit = s.timeout or max(default_timeout, LONG.get(s.name, 0))
    if need is not None and need.status != "PASS":
        code, text = 1, "NOT BUILT: %s is %s" % (need.name, need.status)
    else:
        try:
            code, text = s.func(s, env, limit) if s.func else execute(s, s.cmd, s.cwd, limit, env)
            if code and CRASHED.search(text):   # (the compiler itself fell over, no error in the code: once more)
                time.sleep(30)
                again = s.func(s, env, limit) if s.func else execute(s, s.cmd, s.cwd, limit, env)
                code, text = again[0], text + "\n[the compiler crashed (this PC out of memory?): run again]\n" + again[1]
                s.note = "the compiler crashed the first time"
        except Exception as e:  # noqa: BLE001
            code, text = 1, "could not run: %s: %s" % (type(e).__name__, e)
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    skips = [ln.strip() for ln in lines if re.match(r"^\s*(SKIP(PED)?\b|skip(ped|s)?\b)", ln, re.I)]
    m = re.search(r"^OK \(skipped=(\d+)\)", text, re.M)
    if code is None:
        s.status = "TIMEOUT"
    elif code != 0:
        s.status = "FAIL"
    elif s.group == "harness" and re.search(r"^FAIL\b", text, re.M) and not s.name.startswith("build"):
        s.status = "FAIL"   # (an engine suite says so in its lines too)
    elif re.search(r"\b0 passed, 0 failed, [1-9]\d* skipped", text):   # (run_suites.py: nothing ran)
        s.status = "SKIP"
    elif skips and not re.search(r"\bOK\b|\bpass(ed)?\b|\bPASS\b|\b0 fail", text, re.I):
        s.status = "SKIP"
    else:
        s.status = "PASS"
        if skips or m:
            s.note = (s.note + "; " if s.note else "") + "parts skipped: " + ("; ".join(x[:160] for x in skips[:3]) if skips else m.group(1))
    s.tail = "\n".join(lines[-40:])
    s.secs = time.time() - t0
    os.makedirs(os.path.join(OUT, "log"), exist_ok=True)
    s.log = os.path.join(OUT, "log", re.sub(r"[^\w.\-]+", "_", s.name) + ".txt")
    with open(s.log, "w", encoding="utf-8") as f:
        f.write("%s  %s  %.1f s\n%s\n\n%s\n" % (s.status, s.name, s.secs, s.cmd or "", text))
    try:
        rm_tree(tmp)
    except OSError:
        pass
    return s


def run_all(suites, jobs, timeout, times, note):
    """Longest first; a test starts when what it waits for is done and none of its locks is held."""
    by_name = {s.name: s for s in suites}
    waiting = sorted(suites, key=lambda s: -times.get(s.name, 3600 if s.func is run_shard else 60 if s.name.startswith("build") else 20))
    dependents = {}
    for s in suites:
        s.after &= set(by_name)
        for a in s.after:
            dependents[a] = dependents.get(a, 0) + 1
    waiting.sort(key=lambda s: 0 if dependents.get(s.name) else 1)   # (what others wait for goes first)
    done, held, cv, threads = set(), set(), threading.Condition(), []
    tmp_root = tempfile.mkdtemp(prefix="hodtests_")
    index = {s.name: k for k, s in enumerate(suites)}
    running = [0]

    def work(s):
        try:
            run_one(s, index[s.name], timeout, tmp_root, by_name)
        except Exception as e:  # noqa: BLE001  (a full disk, say)
            s.status, s.tail = "FAIL", "the runner could not run it: %s: %s" % (type(e).__name__, e)
        finally:
            with cv:
                running[0] -= 1
                held.difference_update(s.locks)
                done.add(s.name)
                try:
                    note(s)
                finally:
                    cv.notify_all()

    with cv:
        while waiting:
            s = next((x for x in waiting if x.after <= done and not (x.locks & held)), None) if running[0] < jobs else None
            if s is None:
                assert running[0], "tests wait for each other: %s" % [x.name for x in waiting]
                cv.wait()
                continue
            waiting.remove(s)
            held.update(s.locks)
            running[0] += 1
            t = threading.Thread(target=work, args=(s,))
            threads.append(t)
            t.start()
    for t in threads:
        t.join()
    try:
        rm_tree(tmp_root)
    except OSError:
        pass


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def main(argv):
    """Sets the checkout up for the run (a worktree's folders, the tests' paths.json), runs, and puts it back."""
    global PY
    top = worktree_data.main_checkout(ROOT)
    listing = {"--list", "-h", "--help"} & set(argv)
    try:
        if top and not listing:
            made = worktree_data.on(top, ROOT)
            print("a worktree of %s: %d folders joined for this run%s" % (top, len(made), "".join(
                "\nnot in the main checkout either: " + n for n in worktree_data.missing(top, ROOT))), flush=True)
        if not os.path.isfile(PY):
            PY = sys.executable
        return run(argv)
    finally:
        try:
            if os.environ.pop("HOD_PATHS_JSON", None):
                rm_tree(os.path.join(OUT, "game_user"))
        except OSError as e:   # (the next run takes it away)
            print("could not remove work/all_tests/game_user: %s" % e)
        finally:
            if top and not listing:   # (all of them: a link left behind would lead a later clean-up into the main checkout)
                worktree_data.off(root=ROOT)


def run(argv):
    opts = {"no_browser": False, "no_harness": False, "shards": 3}
    words, timeout, jobs, verbose, listing, failed, rest, quiet, old = [], 600, 3, False, False, False, False, False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--no-browser", "--no-harness"):
            opts[a[2:].replace("-", "_")] = True
        elif a in ("--timeout", "-j", "--shards"):
            i += 1
            n = max(1, int(argv[i]))
            if a == "--timeout":
                timeout = n
            elif a == "-j":
                jobs = n
            else:
                opts["shards"] = n
        elif a == "-v":
            verbose = True
        elif a == "--list":
            listing = True
        elif a == "--failed":
            failed = True
        elif a == "--quiet-pc":
            quiet, jobs = True, 1
        elif a == "--old-build":
            old = True
        elif a == "--rest":
            rest = True
        elif a.startswith("-"):
            print(__doc__)
            return 2
        else:
            words.append(a.lower())
        i += 1
    if not listing:
        os.makedirs(OUT, exist_ok=True)
        paths, content = os.path.join(OUT, "paths.json"), os.path.join(OUT, "game_user")
        rm_tree(content)
        need = [p for p in ("harmonyrecomp.exe", "stock_v060/game/harmonyrecomp.exe") if not os.path.isfile(os.path.join(ROOT, "recomps", "gamefiles", p))]
        if old and need:
            print("the old build group needs its reference copy: recomps/gamefiles/%s is not here" % need[0])
            return 2
        if test_paths(ROOT, paths, content, old):
            os.environ["HOD_PATHS_JSON"] = paths
        else:
            print("no tests' game in recomps/gamefiles: the tests look for a game as the tools do (paths.json)")
        if old:
            os.environ["HOD_TEST_OLD_BUILD"] = "1"
    times = read_json(TIMES, {})
    suites = collect(opts)
    # the Edge suites, dealt out to the parts: the longest first, each to the part with the least work
    edge = []
    if not opts["no_browser"]:
        r = subprocess.run([PY, "-X", "utf8", "-I", os.path.join(HERE, "run_suites.py"), "--list"], capture_output=True, text=True, encoding="utf-8")
        edge = r.stdout.split() if r.returncode == 0 else []
        if not edge:
            print("run_suites.py --list failed:\n" + r.stdout + r.stderr)
            return 1
    kept = "_old_build.json" if old else ".json"   # (each group its own: the same names, other rules)
    failures = os.path.join(OUT, "failed" + kept)
    last = set(read_json(failures, []))
    ours = lambda name: name in OLD_BUILD if old else not OLD_BUILD.get(name, (False,))[0]   # noqa: E731
    want = lambda name, group: ours(name) and (not words or any(w in name.lower() or w in group for w in words)) and (not failed or name in last)  # noqa: E731
    os.makedirs(OUT, exist_ok=True)
    progress = os.path.join(OUT, "passed" + kept)
    passed = read_json(progress, []) if rest else []
    if not rest and not listing and os.path.isfile(progress):   # (an earlier run's: not this one's)
        os.remove(progress)
    edge = [n for n in edge if want("edge " + n, "browser") and "edge " + n not in passed]
    parts = [s for s in suites if s.func is run_shard]
    for s in parts:
        s.suites, s.old = [], old
    load = [0.0] * len(parts)
    for n in sorted(edge, key=lambda n: -times.get("edge " + n, 10)):
        k = load.index(min(load))
        parts[k].suites.append(n)
        load[k] += times.get("edge " + n, 10) + 1
    picked = {s.name for s in suites if (s.suites if s.func is run_shard else want(s.name, s.group))}
    left_out = [s.name for s in suites if s.name in QUIET and s.name in picked and not quiet]
    picked = {n for n in picked if n in QUIET} if quiet else picked - set(left_out)
    more = True
    while more:   # (and what the picked ones wait for)
        add = {a for s in suites if s.name in picked for a in s.after} - picked
        if words or failed or quiet:   # (a named engine suite needs its own build and the Lua / wasm3 objects, not every build)
            keep = {getattr(s, "needs_build", None) for s in suites if s.name in picked}
            add = {a for a in add if not a.startswith(("build ", "run ")) or a in keep or a in ("build lua", "build wasm", "build charhost", "build fork loader")}
        more = bool(add)
        picked |= add
    suites = [s for s in suites if s.name in picked and s.name not in left_out]   # (left out, though others wait for it)
    skipped = [(p, n) for p, n in NOT_RUN.items() if os.path.exists(os.path.join(ROOT, p)) and not (words or failed or quiet or old)]
    skipped += [(n, ("a quiet PC", QUIET[n] + "; --quiet-pc runs it")) for n in left_out]
    if not (words or failed or quiet or old):
        skipped += [(n, ("--old-build", why)) for n, (only, why) in OLD_BUILD.items() if only]
    if listing:
        for s in suites:
            print("%-13s %s%s" % (s.group, s.name, ": " + " ".join(s.suites) if s.func is run_shard else ""))
        for p, (n, why) in skipped:
            print("%-13s %s (needs %s: %s)" % ("NOT RUN", p, n, why))
        return 1 if any(s.status == "UNLISTED" for s in suites) else 0
    if not suites:
        print("no test matches", words or "(nothing failed last time)")
        others = [n for n, (only, _) in OLD_BUILD.items() if only and any(w in n.lower() for w in words)]
        if others and not old:
            print("only in the old build group (--old-build): %s" % ", ".join(others))
        return 2
    t0 = time.time()
    if rest:
        print("%d tests had passed already" % sum(s.name in passed for s in suites))
        suites = [s for s in suites if s.name not in passed]
    ready = [s for s in suites if s.status == "?"]
    n = [0]

    def note(s):
        n[0] += 1
        got = [r.name for r in s.rows or [] if r.status == "PASS"] if s.func is run_shard else [s.name] * (s.status == "PASS")
        if got:   # (an Edge part counts by its suites: the next run deals them out anew)
            passed.extend(got)
            with open(progress, "w", encoding="utf-8") as f:
                json.dump(passed, f, indent=1)
        print("[%d/%d] %-8s %6.1fs  %s" % (n[0], len(ready), s.status, s.secs, s.name), flush=True)
        for r in s.rows or []:
            if r.status in ("FAIL", "TIMEOUT"):
                print("          %-8s %s" % (r.status, r.name), flush=True)

    run_all(ready, jobs, timeout, times, note)
    rows = []   # (a browser part counts as its suites)
    for s in suites:
        rows += s.rows if s.rows else [s]
    for s in rows + [s for s in suites if s.rows]:
        if s.status == "PASS":
            times[s.name] = round(s.secs, 1)
    bad = [s for s in rows if s.status not in ("PASS", "SKIP")]
    for path, val in ((TIMES, times), (failures, [s.name for s in bad])):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(val, f, indent=1)

    lines = ["%-13s %5s %5s %5s %5s" % ("group", "pass", "fail", "skip", "t/o")]
    for g in dict.fromkeys(s.group for s in rows):
        c = [sum(1 for s in rows if s.group == g and s.status in st) for st in (("PASS",), ("FAIL", "UNLISTED"), ("SKIP",), ("TIMEOUT",))]
        lines.append("%-13s %5d %5d %5d %5d" % ((g,) + tuple(c)))
    counts = {}
    for s in rows:
        counts[s.status] = counts.get(s.status, 0) + 1
    lines += ["", "total %d tests in %.0f s, %d at a time: %s" % (len(rows), time.time() - t0, jobs,
                                                                ", ".join("%d %s" % (v, k) for k, v in sorted(counts.items())))]
    for s in rows:
        if s.status == "SKIP":
            lines.append("SKIP     %s: %s" % (s.name, (s.tail.splitlines() or [""])[-1][:200]))
    for s in rows:
        if s.note:
            lines.append("partly   %s: %s" % (s.name, s.note[:300]))
    for p, (need, why) in skipped:
        lines.append("NOT RUN  %s (needs %s: %s)" % (p, need, why))
    for s in bad:
        lines.append("%-8s %s" % (s.status, s.name))
    both = [n for n, (only, _) in OLD_BUILD.items() if not only]
    if not (words or failed or quiet or old):
        lines.append("OLD RULES %d more tests check OpenHoD here and the older PC build with --old-build" % len(both))
    lines.append("%d FAILING" % len(bad) if bad else "ALL GREEN" + (" (the old build group)" if old and not (words or failed or rest) else " (only the tests picked)" if words or failed or rest or quiet else ""))
    text = "\n".join(lines)
    print("\n" + "\n".join(ln for ln in lines if not ln.startswith("partly")))
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
        for s in bad:
            f.write("\n=== %s  %s  %s (%.1f s)\n%s\n" % (s.status, s.group, s.name, s.secs, s.tail))
        f.write("\n" + "".join("%-8s %7.1f s  %s\n" % (s.status, s.secs, s.name) for s in sorted(rows, key=lambda s: -s.secs)))
    print("list: %s   full outputs: %s" % (rel(REPORT), rel(os.path.join(OUT, "log"))))
    if verbose:
        for s in bad:
            print("\n--- %s [%s]\n%s" % (s.name, s.status, "\n".join(s.tail.splitlines()[-12:])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
