"""The development checkout's own copy of the game's files, for the tests and generators: the one place that says where
they are. recomps/gamefiles (not in git; HOD_GAMEFILES names another folder), real copies made by
work/openhod_switch_1223/make_user_install.py --gamefiles and make_reference.py:

  GAME        an OpenHoD install: EXE, assets/, dlc/ (the package files), user/ (the 13 official DLC installed, no save)
  RECOMPILED  the C++ code recompiled from the game (title update 2), a folder per module: read as a listing (CHECKOUT:
              the folder around it, laid out as a HarmonyRecomp checkout)
  SAVE        a real save file, to read
  STOCK       the stock v0.6.0 build OpenHoD comes from (exe, map, libraries; STOCK_TAG: as its setup builds it), only
              for the checks of what the tools say about that build
  STOCK_SDK   that build's SDK headers (include/, simde/), to compile RECOMPILED code in a test

The tests check what the tools do for OpenHoD. What they do for the stock build (its limits, module addresses, code patches,
the HoD proxy) is the "old build" group: tools/run_all_tests.py --old-build runs it, with HOD_TEST_OLD_BUILD=1 set.

  TEST_EXE    the game of the run: EXE, in the old build group STOCK_EXE
  OLD_EXE     for a part that only makes sense for the stock build: STOCK_EXE in that group, else "" (no such file: skipped)

Read only, and never the player's own install (gamepaths.detect()). Without the folder a test skips its real-file part.
"""
import os

from . import gamepaths

HOME = os.environ.get("HOD_GAMEFILES") or os.path.join(gamepaths.ROOT, "recomps", "gamefiles")
GAME = HOME
EXE = os.path.join(GAME, "harmonyrecomp.exe")
ASSETS = os.path.join(GAME, "assets")
DATA = os.path.join(ASSETS, "data")
USER = os.path.join(GAME, "user")
PACKAGES = os.path.join(USER, "0000000000000000", gamepaths.TITLE_ID, "00000002")
CHECKOUT = os.path.join(HOME, "code")
RECOMPILED = os.path.join(CHECKOUT, "generated")
SAVE = os.path.join(HOME, "save", "savedata.dat")
STOCK = os.path.join(HOME, "stock_v060", "game")
STOCK_EXE = os.path.join(STOCK, "harmonyrecomp.exe")
STOCK_TAG = os.path.join(HOME, "stock_v060", "tag")
STOCK_SDK = os.path.join(HOME, "stock_v060", "sdk")
OLD_BUILD = os.environ.get("HOD_TEST_OLD_BUILD") == "1"
TEST_EXE = STOCK_EXE if OLD_BUILD else EXE
OLD_EXE = STOCK_EXE if OLD_BUILD else ""


def use_test_game():
    """This process works on TEST_EXE (toolcaps.tool_exe), whatever game paths.json names. -> whether that is the stock build."""
    from . import library
    library.PATHS["exe"] = TEST_EXE if os.path.isfile(TEST_EXE) else None
    return OLD_BUILD


def old_builds():
    """{"builds": [...]} for a test's made-up format 1 mod with scripts: the stock build has to be named there, OpenHoD takes the
    mod without."""
    if not OLD_BUILD or not os.path.isfile(STOCK_EXE):
        return {}
    from . import hodmod
    return {"builds": [{"name": hodmod.identify(STOCK_EXE)["build"], "family": "harmonyrecomp", "sha256": "", "tested": True}]}


def use_stock():
    """For a check of the stock build's rules inside a test of both: this process works on STOCK_EXE (toolcaps.tool_exe). Without
    the reference copy: no game, which counts as stock too."""
    from . import library
    library.PATHS["exe"] = STOCK_EXE if os.path.isfile(STOCK_EXE) else None
