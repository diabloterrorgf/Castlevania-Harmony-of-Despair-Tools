"""More than 32 stages in the chapter list (docs/research/DLC_99_AND_HODPATCH.md §7.2 and §11.3 step 5;
T-proxy-chapters-over-32): with a HoD proxy that carries "hodstagelist99 1" the Mod Loader lets the list hold 99 stages,
and a Start with more than 32 names the proxy's "stage-list-99", keeps the proxy placed and refuses without it.
Offline: the proxy's marks are stood in for; nothing is written.
  .venv/Scripts/python.exe -I tools/modloader/test_stage_list_99.py"""
import inspect
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402
from modloader import hodmods  # noqa: E402
ml.fork_chapters = lambda *a: False   # (stage-list-99 is the stock build's: OpenHoD holds 99 by itself)

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def pk(package, *chapters, kind="mod"):
    return {"package": package, "name": "p%d" % package, "kind": kind, "stages": [{"stage": "s", "chapter": c} for c in chapters]}


real = hodmods.Mods.stagelist_ready
try:
    hodmods.Mods.stagelist_ready = classmethod(lambda cls: True)
    check(ml.max_stages() == 99, "with stage-list-99 the list may hold 99 stages")
    hodmods.Mods.stagelist_ready = classmethod(lambda cls: False)
    check(ml.max_stages() == 32, "without it, 32 as before")
finally:
    hodmods.Mods.stagelist_ready = real
check(ml.MAX_STAGES == 32 and ml.LIST_STAGES == 99, "the game's own count stays 32; the patched one is 99")
check(hodmods.Mods.STAGELIST_MARK == b"hodstagelist99 1", "the proxy mark the Mod Loader looks for")
src = open(os.path.join(TOOLS, "hodproxy", "stagelist.h"), encoding="utf-8").read()
check('kMark[] = "hodstagelist99 1"' in src and 'kId[] = "stage-list-99"' in src, "stagelist.h carries the same mark and id")
check(hodmods.Mods.STAGELIST_MARK in {m for m in (hodmods.Mods.CHAPTERS_MARK, hodmods.Mods.STAGELIST_MARK)} and
      "cls.STAGELIST_MARK) if m in b" in inspect.getsource(hodmods.Mods._proxy_marks), "the mark is read from the proxy")

# ---- the list's stage count: base 6 plus every installed package's stages
pkgs = [pk(70 + i, 7 + i, kind="official") for i in range(5)] + [pk(20 + i, 12 + i) for i in range(20)] + [pk(80, 32, kind="editor")]
check(ml.list_stages(pkgs) == 32, "base 6 + DLC 5 + 20 mods + the editor's copy = 32")
check(ml.list_stages(pkgs + [pk(90, 33)]) == 33, "one more stage (chapter 33) = 33: stage-list-99 needed")
check(ml.list_stages([pk(1, 12, 13, 14)]) == 9, "a package with three stages counts three")

# ---- Start
ss = inspect.getsource(ml.start_setup)
check("long_list = list_stages(pkgs) > MAX_STAGES" in ss, "Start counts the game's list (every installed package)")
check(re.search(r"if long_list and not HODMODS\.stagelist_ready\(\):\s*\n\s*raise", ss),
      "Start refuses more than 32 stages without stage-list-99")
check(re.search(r"if \(proxy_high or long_list\) and not os\.path\.exists\(ckeep\)", ss)
      and "if proxy_high or long_list:" in ss, "Start keeps the proxy placed for a long list too")
# an OpenHoD build with chapters-99 (T-recomp-fork-stage-list-99): Select a Chapter has a slot per stage, so a long
# list needs no proxy, names no feature and writes no keep file; the list may hold 99
check("long_list = list_stages(pkgs) > MAX_STAGES and not fork_chapters(cfg)" in ss,
      "Start: no proxy for a long list on a chapters-99 fork")
real_fc = ml.fork_chapters
try:
    ml.fork_chapters = lambda cfg=None: True
    hodmods.Mods.stagelist_ready = classmethod(lambda cls: False)
    check(ml.max_stages() == 99, "a chapters-99 fork: the list may hold 99 stages with no proxy")
finally:
    ml.fork_chapters = real_fc
    hodmods.Mods.stagelist_ready = real
check(re.search(r'if long_list:[^\n]*\n\s+env\[hodmod\.HUB_VAR\] = [^\n]*\["stage-list-99"\]', ss),
      "Start names stage-list-99 in HOD_FEATURES")
inst = inspect.getsource(ml.install)
check('st["stage_count"] + 1 > max_stages()' in inst, "Install fills the list up to max_stages()")
check("if stages > max_stages():" in inspect.getsource(ml.apply_plan) if hasattr(ml, "apply_plan") else
      "if stages > max_stages():" in open(ml.__file__, encoding="utf-8").read(), "a plan may hold max_stages() stages")
check('"max_stages": max_stages()' in inspect.getsource(ml.state), "the page's limit is max_stages()")

# ---- F3: hodmods\stagelist.keep next to the game while more than 32 stages are installed (a direct start)
import tempfile  # noqa: E402
real_pk = ml.packages
with tempfile.TemporaryDirectory() as d:
    exe = os.path.join(d, "harmonyrecomp.exe")
    open(exe, "wb").close()
    keep = os.path.join(d, "hodmods", ml.STAGELIST_KEEP)
    cfg = {"exe": exe, "content_root": d}
    try:
        ml.packages = lambda c: pkgs + [pk(90, 33)]
        check(ml.stagelist_keep(cfg) is True and os.path.isfile(keep), "33 stages: stagelist.keep written")
        check(ml.stagelist_keep(cfg) is True and os.path.isfile(keep), "written again: still there, no error")
        ml.packages = lambda c: pkgs
        check(ml.stagelist_keep(cfg) is False and not os.path.exists(keep), "32 stages: stagelist.keep taken away")
        check(ml.stagelist_keep({"exe": "", "content_root": d}) is False, "no game set: nothing done")
        ml.packages = lambda c: pkgs + [pk(90, 33)]
        ml.fork_chapters = lambda cfg=None: True
        check(ml.stagelist_keep(cfg) is False and not os.path.exists(keep),
              "33 stages on a chapters-99 fork: no stagelist.keep (the fork lists them itself)")
    finally:
        ml.packages = real_pk
        ml.fork_chapters = real_fc
check("stagelist_keep(cfg)" in ss and "stagelist_keep(cfg)" in inspect.getsource(ml._relist),
      "Start and every install change keep stagelist.keep right")
hp = open(os.path.join(TOOLS, "hodproxy", "hodproxy.cpp"), encoding="utf-8").read()
check('L"hodmods\\\\stagelist.keep"' in hp and "if (stagelist_wanted(&sl_why))" in hp and
      "if (stagelist_wanted()) stagelist::stop(why);" in hp,
      "the proxy applies stage-list-99 when stagelist.keep is there (and stops when it can't)")

# ---- review item 4: more stages than the grown screen holds is refused at Start (the install plan stops at
# max_stages(), but packages put in by hand or a plan from before can still list more)
check(re.search(r"if list_stages\(pkgs\) > LIST_STAGES and not any_chapters\(cfg\):.*?raise chapterpack\.PackError\(\"the game was not started",
                ss, re.S) is not None, "Start refuses more than 99 stages, but for a game with chapters-any")
check(ml.list_stages([pk(n, 33) for n in range(99 - ml.BASE_CHAPTERS)]) == 99 and
      ml.list_stages([pk(n, 33) for n in range(100 - ml.BASE_CHAPTERS)]) == 100, "list_stages counts the base game")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
