"""Chapters 33-99 in the Mod Loader (docs/research/DLC_99_AND_HODPATCH.md §11.3 step 2; T-proxy-chapters-over-32):
the top chapter NUMBER (99, with a HoD proxy that has the chapters feature) is apart from the stage COUNT (32); online
rooms and starts are refused while a chapter above 32 is installed; Start names the proxy feature "chapters" and keeps
the proxy next to the game. Offline: the install and the proxy are stood in for; nothing is written.
  .venv/Scripts/python.exe -I tools/modloader/test_chapters_over_32.py"""
import inspect
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402
from modloader import hodmods  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def pk(package, *chapters, kind="mod"):
    return {"package": package, "name": "p%d" % package, "kind": kind, "stages": [{"stage": "s", "chapter": c} for c in chapters]}


# ---- the top chapter number
real_ready, real_fork = hodmods.Mods.chapters_ready, ml.fork_chapters
try:
    ml.fork_chapters = lambda cfg=None: False
    hodmods.Mods.chapters_ready = classmethod(lambda cls: True)
    check(ml.top_chapter() == 99, "with the chapters feature mods may go up to chapter 99")
    hodmods.Mods.chapters_ready = classmethod(lambda cls: False)
    check(ml.top_chapter() == 32, "without it, up to 32 as before")
    ml.fork_chapters = lambda cfg=None: True
    check(ml.top_chapter() == 99, "an OpenHoD build with chapters-99: up to 99 with no proxy feature")
finally:
    hodmods.Mods.chapters_ready, ml.fork_chapters = real_ready, real_fork
# fork_chapters: the stamp's "chapters-99" feature of the chosen game (FORK_HEAP_AND_CHAPTERS_DESIGN.md 2.3)
from hodlib import enemyproxy  # noqa: E402
real_has = enemyproxy.fork_has_feature
try:
    seen = []
    enemyproxy.fork_has_feature = lambda exe, name: seen.append(name) or name == "chapters-99"
    check(ml.fork_chapters({"exe": os.path.join(HERE, "no_such_game.exe")}) is True and seen == ["chapters-99"],
          "fork_chapters asks the stamp for chapters-99")
    check(ml.fork_chapters({}) is False, "fork_chapters: no game chosen, no fork")
    enemyproxy.fork_has_feature = lambda exe, name: False
    check(ml.fork_chapters({"exe": os.path.join(HERE, "no_such_game.exe")}) is False, "fork_chapters: a build without it")
finally:
    enemyproxy.fork_has_feature = real_has
ss0 = inspect.getsource(ml.start_setup)
check("proxy_high = high if not fork_chapters(cfg) else []" in ss0 and "if proxy_high or long_list:" in ss0
      and "(proxy_high or long_list) and not os.path.exists(ckeep)" in ss0
      and "netplay_chapters_check(cfg, high)" in ss0,
      "Start on a chapters-99 build: no chapters.keep and no proxy for 33-99; online still refuses them (high)")
check(re.search(r"if proxy_high:[^\n]*\n(?:\s*#[^\n]*\n)*\s+env\[hodmod\.HUB_VAR\][^\n]*\"chapters\"", ss0) is not None
      and not re.search(r"if high:[^\n]*\n(?:\s*#[^\n]*\n)*\s+env\[hodmod\.HUB_VAR\][^\n]*\"chapters\"", ss0),
      "Start names the proxy's chapters feature only when the proxy keeps 33-99 (not on a chapters-99 fork)")
check(ml.MAX_STAGES == 32 and ml.TOP_CHAPTER == 99, "the stage count stays 32; the top number is 99")
check(hodmods.Mods.CHAPTERS_MARK == b"hodchapters 1", "the proxy mark the Mod Loader looks for")
src = open(os.path.join(TOOLS, "hodproxy", "chapters.h"), encoding="utf-8").read()
check('kMark[] = "hodchapters 1"' in src, "chapters.h carries the same mark")

# ---- installed chapters above 32
check(ml.high_chapters([pk(21, 12), pk(40, 33), pk(41, 99, 50), pk(5, 7, kind="official")]) == [33, 50, 99],
      "the chapters above 32, sorted")
check(ml.high_chapters([pk(21, 12), pk(31, 32)]) == [], "none above 32")

# ---- online refused while one is installed
real_cfg, real_pk = ml.config, ml.packages
try:
    ml.config = lambda: {"exe": "x", "content_root": "y"}
    ml.packages = lambda cfg: [pk(21, 12), pk(40, 33)]
    try:
        ml.online_chapters_check()
        check(False, "online refused with chapter 33 installed")
    except RuntimeError as e:
        check("chapter 33 is installed above 32" in str(e), "online refused with chapter 33 installed: %s" % e)
    ml.packages = lambda cfg: [pk(21, 12)]
    try:
        ml.online_chapters_check()
        check(True, "online allowed with chapters 1-32 only")
    except RuntimeError as e:
        check(False, "online allowed with chapters 1-32 only (%s)" % e)
    # an OpenHoD build with online-chapters-99 (OPENHOD_LIMITS.md 4): online takes 33-99, no refusal
    ml.packages = lambda cfg: [pk(21, 12), pk(40, 33)]
    real_has2 = enemyproxy.fork_has_feature
    try:
        seen = []
        enemyproxy.fork_has_feature = lambda exe, name: seen.append(name) or name == "online-chapters-99"
        try:
            ml.online_chapters_check()
            check("online-chapters-99" in seen, "online allowed with chapter 33 on an online-chapters-99 build")
        except RuntimeError as e:
            check(False, "online allowed with chapter 33 on an online-chapters-99 build (%s)" % e)
        check(ml.fork_online_chapters({}) is False, "fork_online_chapters: no game chosen, no fork")
        enemyproxy.fork_has_feature = lambda exe, name: name == "chapters-99"
        try:
            ml.online_chapters_check()
            check(False, "a chapters-99 build without online-chapters-99 still refuses chapter 33 online")
        except RuntimeError as e:
            check("chapter 33 is installed above 32" in str(e),
                  "a chapters-99 build without online-chapters-99 still refuses chapter 33 online")
    finally:
        enemyproxy.fork_has_feature = real_has2
finally:
    ml.config, ml.packages = real_cfg, real_pk
check("online_chapters_check()" in inspect.getsource(ml.fork_online_route), "the Online window's start is refused too")

# ---- the game's own online play (netplay_enabled in harmonyrecomp.toml): Start refuses a chapter above 32 (F2)
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    exe = os.path.join(d, "harmonyrecomp.exe")
    open(exe, "wb").close()
    toml = os.path.join(d, "harmonyrecomp.toml")
    for text, want, what in (("netplay_enabled = true\n", True, "on"), ('netplay_enabled = "TRUE"  # x\n', True, "quoted, a comment"),
                             ("netplay_enabled = false\n", False, "off"), ("fullscreen = true\n", False, "no key"),
                             ("﻿netplay_enabled = true\r\n", True, "BOM, CRLF")):
        with open(toml, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        check(ml.netplay_on(exe) is want, "netplay_on: %s -> %s" % (what, want))
    os.remove(toml)
    check(ml.netplay_on(exe) is False, "netplay_on: no settings file -> off")
    with open(toml, "w", encoding="utf-8") as f:
        f.write("netplay_enabled = true\n")
    try:
        ml.netplay_chapters_check({"exe": exe}, [33, 99])
        check(False, "Start refused with online play on and chapters 33, 99")
    except Exception as e:
        check("online play keeps to chapters 1-32" in str(e) and "33, 99 are installed" in str(e),
              "Start refused with online play on and chapters 33, 99: %s" % e)
    try:
        ml.netplay_chapters_check({"exe": exe}, [])
        check(True, "Start allowed with online play on and chapters 1-32 only")
    except Exception as e:
        check(False, "Start allowed with online play on and chapters 1-32 only (%s)" % e)
    real_has3 = enemyproxy.fork_has_feature
    try:
        enemyproxy.fork_has_feature = lambda exe, name: name == "online-chapters-99"
        ml.netplay_chapters_check({"exe": exe}, [33, 99])
        check(True, "Start allowed with online play on and chapters 33, 99 on an online-chapters-99 build")
    except Exception as e:
        check(False, "Start allowed with online play on and chapters 33, 99 on an online-chapters-99 build (%s)" % e)
    finally:
        enemyproxy.fork_has_feature = real_has3
check(re.search(r"netplay_chapters_check\(cfg, high\)[^\n]*\n\s+if proxy_high or long_list:", inspect.getsource(ml.start_setup)),
      "Start checks online play before the proxy gates (and before the save remap)")

# ---- Start: the proxy feature and its keep file
ss = inspect.getsource(ml.start_setup)
check("high = high_chapters(own)" in ss, "Start looks at the installed chapters (not Play's scratch copy)")
check(re.search(r"high = high_chapters\(own\)\s+old_build_check\(cfg, high\)", ss), "and first for chapters an older OpenHoD can't keep records for")
_was = ml.fork_chapters, ml.any_chapters
try:
    for fork, new, high, refused in ((True, False, [40, 102], True), (True, False, [33, 99], False), (True, True, [40, 102, 5000], False),
                                     (False, False, [102], False)):
        ml.fork_chapters, ml.any_chapters = lambda cfg=None: fork, lambda cfg=None: new
        try:
            ml.old_build_check({}, high)
            said = ""
        except ml.chapterpack.PackError as e:
            said = str(e)
        check(bool(said) == refused and (not refused or ("chapter 102 is above 99" in said and "40" not in said and "update OpenHoD" in said)),
              "an OpenHoD with%s chapters-any, chapters %s: %s" % ("" if new else "out", high, "refused" if refused else "started"))
finally:
    ml.fork_chapters, ml.any_chapters = _was
check('"chapters.keep"' in ss and "chapters_ready()" in ss and "proxy_current" in ss,
      "Start keeps the proxy placed and refuses without the chapters feature")
check(re.search(r'if proxy_high:[^\n]*\n(?:\s*#[^\n]*\n)*\s+env\[hodmod\.HUB_VAR\] = [^\n]*\["chapters"\]', ss), "Start names the feature chapters")

# ---- install's range check
ins = inspect.getsource(ml.install)
check("RESERVED < chapter <= top_chapter()" in ins, "install takes 12-99 (with the feature), the editor's 32 still kept")
js = open(os.path.join(HERE, "static", "loader.js"), encoding="utf-8").read()
check("c <= topChapter()" in js and "slot.chapter > st.max_stages && !e.length" in js,
      "the page takes chapters up to top_chapter and lists 33-99 only when used")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
