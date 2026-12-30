"""The stage goes on when every player is a skeleton (hodlib/skeletons.py): the kind file, a built level, its chapter pack and
install, its settings and fingerprint, the format numbers. A real build in a temp folder, no game.
  .venv/Scripts/python.exe -I tools/hodlib/test_skeletons.py"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import build_package, chapterpack, gamepieces, levelsettings, modmatch, sharepack, skeletons, stagefp, toolcaps, version  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)

fails = []


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (detail,)))
    cond or fails.append(what)


ok("the file: each stage once, sorted, no odd names", skeletons.text(["stage41_00", "stage40_00", "stage41_00", "a b", None]) ==
   "skeletons 1\nstage40_00\nstage41_00\n")
ok("no stage, no file", skeletons.text([]) == "" == skeletons.text(["a b"]))
ok("only true is on", skeletons.on({"skeletons_go_on": True}) and not any(
    skeletons.on(v) for v in ({"skeletons_go_on": 1}, {"skeletons_go_on": "true"}, {}, None, [])))
ok("a mod whose script asks for it must match online", "skeletons_go_on" in modmatch.WORLD_CALLS)

scratch = tempfile.mkdtemp(prefix="hod_skeletons_")
try:
    ROOT = os.path.dirname(os.path.dirname(HERE))
    base = gamepieces.read(os.path.join(ROOT, "examples", "levels", "Twenty Foes Example.json"))
    base.update(package=31, chapter=31, stage="stage31_99", name="zz_skeletons_test", id="zzskeletons")
    base.pop("skeletons_go_on", None)
    on = dict(copy.deepcopy(base), skeletons_go_on=True)
    ok("the numbers of a level with it", sharepack._level_format(on) == 19 <= version.LEVEL_FORMAT and
       sharepack.pack_version_of(on) == 17 <= version.SHARE_PACK_VERSION)
    ok("... and without: as before", sharepack._level_format(base) < 19 and sharepack.pack_version_of(base) < 17)
    has = toolcaps.has_feature
    try:
        toolcaps.has_feature = lambda f, *a: f != skeletons.FEATURE
        ok("an older OpenHoD: the build says so", any("Skeletons fight on" in n for n in build_package.script_notes(on)) and
           any("skeleton" in n for n in build_package.script_notes(dict(base, level_script="hod.skeletons_go_on()"))) and
           not any("skeleton" in n for n in build_package.script_notes(base)))
        toolcaps.has_feature = lambda f, *a: True
        ok("a build with it: no note", not build_package.script_notes(on))
    finally:
        toolcaps.has_feature = has
    r0 = build_package.build(copy.deepcopy(base), install=False, out_dir=os.path.join(scratch, "a"))
    r1 = build_package.build(copy.deepcopy(on), install=False, out_dir=os.path.join(scratch, "b"))
    ok("the build says it, only then", r1.get("skeletons_go_on") is True and "skeletons_go_on" not in r0)
    with open(os.path.join(r1["path"], "editor_project.json"), encoding="utf-8") as f:
        ok("the built level keeps it", skeletons.on(json.load(f)))
    ok("it needs no game mod", r0["needs_hodmods"] == r1["needs_hodmods"], r1["needs_hodmods"])
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r1["stage"],
           "map": r1["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzskeletons", "music_packs": [],
           "needs_hodmods": [], "made_with": version.made_with(version.EDITOR, level_format=19)}
    fps = {}
    for v in (True, None, False, "yes"):
        pk = os.path.join(scratch, "%s%s" % (v, chapterpack.EXT))
        chapterpack.export_package(r1["path"], os.path.join(r1["path"], r1["content_id"] + ".header"), pk, dict(man, skeletons_go_on=v))
        info = chapterpack.read_manifest(pk)
        ok("%r: the pack %s" % (v, "has it, format 17" if v is True else "has none"), skeletons.on(info) == (v is True) and
           (info["format"] == chapterpack.FORMAT_SKELETONS) == (v is True), (info.get("skeletons_go_on"), info["format"]))
        inst = chapterpack.install(pk, os.path.join(scratch, "c%s" % v), os.path.join(scratch, "h%s" % v), 40, 40)["folder"]
        with open(os.path.join(inst, "mod.json"), encoding="utf-8") as f:
            mod = json.load(f)
        ok("  the install too", skeletons.on(mod) == (v is True))
        fps[v] = levelsettings.digest(levelsettings.package_settings(inst))
    ok("it is in the level's settings, so in its fingerprint online; nothing else is", fps[True] != fps[None] == fps[False] == fps["yes"], fps)
    ok("an editor's install reads the same", levelsettings.project_settings(on).get("skeletons_go_on") is True and
       "skeletons_go_on" not in levelsettings.project_settings(base))
    ok("the online version uses those settings", "levelsettings" in open(stagefp.__file__, encoding="utf-8").read())
finally:
    shutil.rmtree(scratch, ignore_errors=True)
print("%d FAILED" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
