"""A chapter that leads into another (hodlib/nextchapter.py): the kind file, a built level, its chapter pack and install, its
settings and fingerprint, the format numbers. A real build in a temp folder, no game.
  .venv/Scripts/python.exe -I tools/hodlib/test_nextchapter.py"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import build_package, gamelinks, gamepieces, identity, chapterpack, levelsettings, modmatch, nextchapter, sharepack, stagefp, toolcaps, version  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)
fails = []


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (detail,)))
    cond or fails.append(what)


A, B = "e3aba805-1edb-410a-894d-fca76d81b2ad", "11111111-2222-4333-8444-555555555555"
KEY = nextchapter.KEY
ok("the file: a line a stage, sorted, no odd names or numbers", nextchapter.text({"stage41_00": B, "stage40_00": A.upper(), "a b": A, "s": "35"}) ==
   "next_chapter 1\nstage40_00 %s\nstage41_00 %s\n" % (A, B))
ok("a stage that leads into itself", nextchapter.text({"stage40_00": A, "s": B}, {"stage40_00"}) == "next_chapter 1\ns %s\nstage40_00 %s self\n" % (B, A))
ok("the played level's own chapter", nextchapter.text({"s": B}, (), {"s": A, "t": None}) == "next_chapter 1\ns %s\ns %s own\n" % (B, A))
ok("no stage, no file", nextchapter.text({}) == "" == nextchapter.text({"a b": A}))
ok("a chapter by its uuid, with a name for people", nextchapter.of({KEY: {"uuid": A.upper(), "name": "Cave", "x": 1}}) == {"uuid": A, "name": "Cave"} and
   nextchapter.of({KEY: {"uuid": A}}) == {"uuid": A, "name": ""})
ok("anything else is none", not any(nextchapter.of(v) for v in (
    {}, None, [], {KEY: A}, {KEY: 35}, {KEY: {"uuid": 35}}, {KEY: {"uuid": "35"}}, {KEY: {"name": "Cave"}},
    {KEY: {"uuid": "00000000-0000-0000-0000-000000000000"}})))
ok("a mod whose script asks for it must match online", "next_chapter" in modmatch.WORLD_CALLS)

scratch = tempfile.mkdtemp(prefix="hod_nextchapter_")
try:
    ROOT = os.path.dirname(os.path.dirname(HERE))
    base = gamepieces.read(os.path.join(ROOT, "examples", "levels", "Twenty Foes Example.json"))
    base.update(package=31, chapter=31, stage="stage31_99", name="zz_nextchapter_test", id="zznextchapter")
    base.pop(KEY, None)
    to = {"uuid": A, "name": "Cave"}
    on = dict(copy.deepcopy(base), **{KEY: to})
    ok("the numbers of a level with it", sharepack._level_format(on) == 20 <= version.LEVEL_FORMAT and
       sharepack.pack_version_of(on) == 18 <= version.SHARE_PACK_VERSION)
    ok("... and without: as before", sharepack._level_format(base) < 20 and sharepack.pack_version_of(base) < 18)
    has = toolcaps.has_feature
    try:
        toolcaps.has_feature = lambda f, *a: f != nextchapter.FEATURE
        ok("an older OpenHoD: the build says so", any("Next chapter" in n for n in build_package.script_notes(on)) and
           any("another chapter" in n for n in build_package.script_notes(dict(base, level_script="hod.next_chapter('%s')" % A))) and
           not any("another chapter" in n for n in build_package.script_notes(base)))
        toolcaps.has_feature = lambda f, *a: True
        ok("a build with it: no note", not build_package.script_notes(on))
    finally:
        toolcaps.has_feature = has
    r0 = build_package.build(copy.deepcopy(base), install=False, out_dir=os.path.join(scratch, "a"))
    r1 = build_package.build(copy.deepcopy(on), install=False, out_dir=os.path.join(scratch, "b"))
    ok("the build says it, only then", r1.get(KEY) == to and KEY not in r0)
    with open(os.path.join(r1["path"], "editor_project.json"), encoding="utf-8") as f:
        ok("the built level keeps it", nextchapter.of(json.load(f)) == to)
    ok("it needs no game mod", r0["needs_hodmods"] == r1["needs_hodmods"], r1["needs_hodmods"])
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r1["stage"],
           "map": r1["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zznextchapter", "music_packs": [],
           "needs_hodmods": [], "made_with": version.made_with(version.EDITOR, level_format=20)}
    fps = []
    for i, v in enumerate((to, dict(to, name="Cavern"), {"uuid": B, "name": "Cave"}, None, 35, {"name": "Cave"})):
        good = i < 3
        pk = os.path.join(scratch, "%d%s" % (i, chapterpack.EXT))
        chapterpack.export_package(r1["path"], os.path.join(r1["path"], r1["content_id"] + ".header"), pk, dict(man, **{KEY: v}))
        info = chapterpack.read_manifest(pk)
        ok("%r: the pack %s" % (v, "has it, format 18" if good else "has none"), nextchapter.of(info) == (v if good else None) and
           (info["format"] == chapterpack.FORMAT_NEXT_CHAPTER) == good, (info.get(KEY), info["format"]))
        inst = chapterpack.install(pk, os.path.join(scratch, "c%d" % i), os.path.join(scratch, "h%d" % i), 40, 40)["folder"]
        with open(os.path.join(inst, "mod.json"), encoding="utf-8") as f:
            ok("  the install too", nextchapter.of(json.load(f)) == (v if good else None))
        fps.append(levelsettings.digest(levelsettings.package_settings(inst)))
    ok("the chapter is in the level's fingerprint online, its name is not", fps[0] == fps[1] and len({fps[0], fps[2], fps[3]}) == 3 and
       fps[3] == fps[4] == fps[5], fps)
    ok("an editor's install reads the same", levelsettings.project_settings(on).get(KEY) == A and KEY not in levelsettings.project_settings(base))
finally:
    shutil.rmtree(scratch, ignore_errors=True)
print("%d FAILED" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
