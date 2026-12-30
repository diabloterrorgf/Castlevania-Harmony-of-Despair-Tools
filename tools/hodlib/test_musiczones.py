"""Music zones outside the game: zones are cleaned as the build and the loader clean them, the built-in .hodmod matches
its maker, installed packages are read for their zones, a level's build carries them, packs the tracks they play and
needs the mod, its chapter carries them, and the Mod Loader writes the mod's data file. Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_musiczones.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, hodmod, musiczones, toolcaps, version  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import hodmods  # noqa: E402
import make_hodmods  # noqa: E402
from hodlib import gamefiles  # noqa: E402
OLD = gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


toolcaps.is_fork = lambda exe: False   # (the Wrex numbers whatever game this PC has; the fork ones are tried below)

Z = {"x": 256, "y": 192, "w": 512, "h": 384, "cue": "BGM_DLC01_05"}

# ---------------------------------------------------------------- cleaning
ok("a good zone is kept as it is", musiczones.clean_zones([Z]) == [Z])
ok("extra keys go", musiczones.clean_zones([dict(Z, note="x")]) == [Z])
bad = [dict(Z, x=1.5), dict(Z, w=0), dict(Z, x=-16), dict(Z, x=0x10000 - 8, w=16), dict(Z, cue="bad name"),
       dict(Z, cue="A" * 32), dict(Z, cue=""), dict(Z, y=True), "zone", None, {k: v for k, v in Z.items() if k != "cue"}]
ok("bad zones are left out", musiczones.clean_zones(bad + [Z]) == [Z], musiczones.clean_zones(bad + [Z]))
for b in bad:
    try:
        musiczones.clean_zones([Z, b], strict=True)
        ok("strict refuses %r" % (b,), False)
    except ValueError as e:
        ok("strict refuses %r, naming zone 2" % (b,), "music zone 2" in str(e), str(e))
ok("not a list: none", musiczones.clean_zones({"x": 1}) == [] and musiczones.clean_zones(None) == [])
ok("too many for the game: all kept, never cut", len(musiczones.clean_zones([Z] * 70)) == 70)
try:
    musiczones.clean_zones([Z] * 65, strict=True)
    ok("strict refuses 65", False)
except ValueError as e:
    ok("strict refuses 65", "at most 64" in str(e), str(e))
toolcaps.is_fork = lambda exe: True   # (an OpenHoD build: the zone cap is a sanity cap, T-recomp-fork-limit-tool-caps)
if not OLD:   # (today's OpenHoD, the tests' own: no cap)
    ok("OpenHoD with level-tables: no cap, strict takes 5000", musiczones.max_zones() is None and
       len(musiczones.clean_zones([Z] * 5000, strict=True)) == 5000)
toolcaps.has_feature = lambda name, exe=None: False   # (an OpenHoD from before level-tables)
ok("OpenHoD: 1025 zones are kept too", len(musiczones.clean_zones([Z] * 1025)) == 1025)
try:
    musiczones.clean_zones([Z] * 1025, strict=True)
    ok("OpenHoD: strict refuses 1025", False)
except ValueError as e:
    ok("OpenHoD: strict refuses 1025", "at most 1024" in str(e), str(e))
ok("OpenHoD: strict takes 1024", len(musiczones.clean_zones([Z] * 1024, strict=True)) == 1024)
ok("OpenHoD: project_zones takes the exe", len(musiczones.project_zones({"music_zones": [Z] * 70}, exe="x")) == 70)
toolcaps.is_fork = lambda exe: False
ok("Wrex again: 70 kept", len(musiczones.project_zones({"music_zones": [Z] * 70}, exe="x")) == 70)
ok("the tracks, in order, each once", musiczones.cues([Z, dict(Z, cue="B"), Z]) == ["BGM_DLC01_05", "B"])
ok("a project's zones", musiczones.project_zones({"music_zones": [Z, 5]}) == [Z] and musiczones.project_zones(None) == [])

# ---------------------------------------------------------------- the built-in mod
# (part of Enhanced Level Editor Features since 2026-12-06: the manifest around a stand-in Jump Boots icon, as
# test_collshapes; the old music-zones.hodmod is no longer built or shipped. Since version 13 the shipped mod is format
# 2: levels.music_zones, no script; the computed data file is checked on its last format 1 build)
ICON = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
        "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS, "output": "icon00_item.dds"},
        "expect_sha256": "0" * 64, "sha256": "1" * 64}
files = dict(make_hodmods.jump_boots_files(), **make_hodmods.music_zones_files())
m = make_hodmods.stamp_uuids(make_hodmods.collision_shapes_manifest_format1(ICON))
p = hodmod.parse_manifest(m, names=list(files))
ok("the mod parses: behaviour, the music-zones script, a computed data file", "behaviour" in p["needs"] and
   p["behaviour"]["data"] == [{"name": "zones", "computed": "music-zones"}] and m["id"] == musiczones.MOD_ID
   and {"id": "music-zones", "lua": make_hodmods.MUSIC_ZONES_SCRIPT} in m["behaviour"]["scripts"])
built = os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod")
bp = hodmod.Patch(built)
ok("its built file (format 2) serves the zones by levels.music_zones, with no script or data file for them",
   bp.m["mod2"].levels.music_zones is True and make_hodmods.MUSIC_ZONES_SCRIPT not in bp.files
   and not any(s.id == "music-zones" for s in bp.m["mod2"].scripts) and "zones" not in bp.m["mod2"].data)
shipped = json.load(open(os.path.join(TOOLS, "modloader", "mods", "shipped.json"), encoding="utf-8"))
ok("the old mod no longer ships", "music-zones" not in shipped["mods"] and
   not os.path.exists(os.path.join(TOOLS, "modloader", "mods", "music-zones.hodmod")))
try:
    hodmod.parse_manifest(dict(m, behaviour=dict(m["behaviour"], data={"zones": {"computed": "nope"}})), names=list(files))
    ok("an unknown computed id is refused", False)
except hodmod.PatchError:
    ok("an unknown computed id is refused", True)

# ---------------------------------------------------------------- installed packages
tmp = tempfile.mkdtemp()
try:
    def pkg(folder, stage, n, meta_name, meta):
        d = os.path.join(tmp, folder, "data", "stage")
        os.makedirs(d)
        sd = StageDef(stage, stage.replace("stage", "map"), 1, 0, 0, 0, 0, 0, "BGM_1_1", "")
        open(os.path.join(d, "stage%02d_def.dat" % n), "wb").write(sd.serialize())
        json.dump(meta, open(os.path.join(tmp, folder, meta_name), "w"))
    pkg("HoDMod_05", "stage05_00", 5, "mod.json", {"music_zones": [Z]})
    pkg("HoDMod_06", "stage06_00", 6, "mod.json", {"music_zones": [dict(Z, cue="no good")]})
    pkg("HoDMod_07", "stage07_00", 7, "mod.json", {})
    pkg("HoDEditor_31", "stage31_99", 31, "editor_project.json", {"music_zones": [Z, dict(Z, x=0, cue="BGM_1_B1")]})
    pkg("HoDMod_08.abc.old", "stage08_00", 8, "mod.json", {"music_zones": [Z]})   # (a swapped-out old install)
    os.makedirs(os.path.join(tmp, "HoDMod_09"))
    open(os.path.join(tmp, "HoDMod_09", "mod.json"), "w").write("{broken")
    got = musiczones.computed(tmp)
    ok("installed packages' zones by stage", got == {"stages": {"stage05_00": [Z], "stage31_99": [Z, dict(Z, x=0, cue="BGM_1_B1")]}},
       got)
    ok("no folder: none", musiczones.computed(os.path.join(tmp, "nope")) == {"stages": {}}
       and musiczones.zones_from_content(None) == {})
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- the Mod Loader's data file
# (the computed data file of a format 1 mod: the last format 1 build of the mod, version 12)
bp1 = hodmod.Patch(hodmod.build_patch(m, files))
mod = {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "chosen": {}, "check": {"plan": {"features": ["behaviour"]}}, "patch": bp1}
try:
    hodmods.Mods.music_zones = {"stages": {"stage31_99": [Z]}}
    bm = hodmods.Mods.behaviour_mods([mod])
    data = bm[0][1]["built"]["data"]
    ok("the loader writes zones from this start's chapters", json.loads(data["zones"]) == {"stages": {"stage31_99": [Z]}}, data)
    inst = hodmods.Mods(os.path.join(TOOLS, "modloader", "mods"), tempfile.mkdtemp(), lambda *a: {}, lambda *a: None,
                        lambda c: None)
    data = inst.behaviour_mods([mod])[0][1]["built"]["data"]   # (as write_behaviour calls it: self.behaviour_mods)
    ok("... also through the loader's instance", json.loads(data["zones"]) == {"stages": {"stage31_99": [Z]}}, data)
    src = open(os.path.join(TOOLS, "modloader", "modloader.py"), encoding="utf-8").read()
    ok("Start sets them on the class the classmethod reads", "hodmods.Mods.music_zones = mz_lua" in src
       and "HODMODS.music_zones" not in src)
    hodmods.Mods.music_zones = None
    data = hodmods.Mods.behaviour_mods([mod])[0][1]["built"]["data"]
    ok("none installed: an empty list", json.loads(data["zones"]) == {"stages": {}}, data)
finally:
    hodmods.Mods.music_zones = None
ok("the loader can name the mod a chapter needs", chapterpack.needable("music-zones").startswith("Enhanced Level Editor Features")
   and chapterpack.needable(musiczones.MOD_ID) == "Enhanced Level Editor Features")

# ---------------------------------------------------------------- OpenHoD (fork src/hod/musiczones.h): its table
def refuses(stages, text):
    try:
        musiczones.fork_text(stages)
    except ValueError as e:
        return text in str(e)
    return False


ok("fork_text: stages sorted, zones in the level's order", musiczones.fork_text(
    {"stage32_00": [dict(Z, cue="B_2")], "stage31_99": [Z, dict(Z, x=0, y=0, w=16, h=16, cue="A")]}) ==
   "musiczones 1\nstage31_99 256 192 512 384 BGM_DLC01_05\nstage31_99 0 0 16 16 A\nstage32_00 256 192 512 384 B_2\n")
ok("fork_text: no zones: no file", musiczones.fork_text({}) == "" and musiczones.fork_text(None) == "" and
   musiczones.fork_text({"stage31_99": []}) == "" and musiczones.fork_text({"stage31_99": None}) == "")
ok("fork_text: the whole stage and its last pixel", musiczones.fork_text(
    {"s": [dict(Z, x=0, y=0, w=0x10000, h=0x10000), dict(Z, x=0xFFFF, y=0xFFFF, w=1, h=1)]}).count("\n") == 3)
for b in bad:
    ok("fork_text refuses %r, naming the stage and zone" % (b,), refuses({"stage31_99": [Z, b]}, "stage stage31_99: music zone 2"))
for name in ("stage 31", "", "s" * 32, "stage/1", 7):
    ok("fork_text refuses the stage name %r" % (name,), refuses({name: [Z]}, "stage name"))
ok("fork_text: 1024 zones in a stage, 1025 refused", musiczones.fork_text({"s": [Z] * 1024}).count("\n") == 1025 and
   refuses({"s": [Z] * 1025}, "at most 1024"))
ok("fork_text: level-tables: no count", musiczones.fork_text({"s": [Z] * 5000}, most=None).count("\n") == 5001)
gone = {}
ok("fork_text: with dropped, only that stage is left out, and named", musiczones.fork_text({"a": [Z] * 1025, "b": [Z]}, gone).count("\n") == 2
   and gone == {"a": 1025}, gone)
toolcaps.is_fork = lambda exe: True
ok("fork_text's cap is toolcaps' fork cap", musiczones.max_zones() == musiczones.FORK_MAX_ZONES)
toolcaps.is_fork = lambda exe: False

# ---------------------------------------------------------------- a level's build and its chapter
scratch = tempfile.mkdtemp(prefix="musiczones_")
try:
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_99", name="zz_musiczones_test", id="zzmusiczones")
    zones = [dict(Z, cue="BGM_1_B1"), dict(Z, x=0, cue="BGM_DLC01_05")]
    r = build_package.build(dict(lvl, music_zones=zones), install=False, out_dir=os.path.join(scratch, "a"))
    ok("a level with zones: the package needs the mod and carries them", r.get("needs_hodmods") == ["collision-shapes"]
       and r.get("music_zones") == zones, (r.get("needs_hodmods"), r.get("music_zones")))
    ep = os.path.join(r["path"], "editor_project.json")
    if os.path.isfile(ep):
        ok("its editor_project.json has them", json.load(open(ep, encoding="utf-8")).get("music_zones") == zones)
    r0 = build_package.build(dict(lvl, music_zones=[]), install=False, out_dir=os.path.join(scratch, "b"))
    ok("none: no need, no zones", r0.get("needs_hodmods") == [] and r0.get("music_zones") == [])
    try:
        build_package.build(dict(lvl, music_zones=[dict(Z, cue="bad cue")]), install=False, out_dir=os.path.join(scratch, "c"))
        ok("a bad zone: the build refuses", False)
    except ValueError as e:
        ok("a bad zone: the build refuses", "music zone 1" in str(e), str(e))
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzmusiczones", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "music_zones": r["music_zones"],
           "made_with": version.made_with(version.EDITOR, level_format=8)}
    pk = os.path.join(scratch, "t" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    info = chapterpack.read_manifest(pk)
    ok("its .hodchapter carries the zones and needs the mod", info["music_zones"] == zones and
       info["needs_hodmods"] == ["collision-shapes"], (info["music_zones"], info["needs_hodmods"]))
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=[]))
    info = chapterpack.read_manifest(pk)
    ok("zones with the need left out still need the mod", info["needs_hodmods"] == ["collision-shapes"], info["needs_hodmods"])
    # (a chapter made before 2026-12-06 names the old game mod by id and uuid: Enhanced Level Editor Features, no re-save)
    from hodlib import levelrefs
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=["music-zones"], needs_mods=[
        {"uuid": musiczones.LEGACY_UUID, "name": "Music zones"}]))
    info = chapterpack.read_manifest(pk)
    ok("an old chapter that needs music-zones: Enhanced Level Editor Features", info["needs_hodmods"] ==
       ["collision-shapes"] and [e["uuid"] for e in info["needs_mods"]] == [levelrefs.ELEF_UUID], info)
    many = [dict(Z, x=k * 16, w=16) for k in range(100)]
    chapterpack.export_package(r["path"], hdr, pk, dict(man, music_zones=many))
    ok("a chapter with 100 zones keeps them all at the install, whatever the game", chapterpack.read_manifest(pk)["music_zones"] == many)
    # (stages at the editor's Install: 32 on the older game, 99 on an OpenHoD build with "chapters-99"; stopped by the
    # second look at the installed levels, right after the count: nothing is written)
    class Past(Exception):
        pass
    looks = []

    def folders():
        looks.append(1)
        if len(looks) % 2 == 0:
            raise Past()
        return []
    from types import SimpleNamespace
    was = build_package.library.stages, build_package.library.loader_chapters, build_package._editor_folders, build_package._installed_project, toolcaps.has_feature
    try:
        build_package.library.stages = lambda *a, **k: [SimpleNamespace(key="zz%d" % k) for k in range(32)]
        build_package.library.loader_chapters = lambda *a, **k: []
        build_package._editor_folders, build_package._installed_project = folders, lambda f: None
        for fork in (False, True):
            toolcaps.has_feature = lambda name, exe=None, fork=fork: fork and name == "chapters-99"
            looks[:] = []
            try:
                build_package._build(dict(lvl, music_zones=[]), None, True)
                got = "built"
            except Past:
                got = "past"
            except ValueError as e:
                got = str(e)
            ok("a 33rd stage at Install: %s" % ("taken on OpenHoD" if fork else "refused on the older game"),
               got == "past" if fork else "at most 32 stages" in got, got)
    finally:
        (build_package.library.stages, build_package.library.loader_chapters, build_package._editor_folders,
         build_package._installed_project, toolcaps.has_feature) = was
    chapterpack.export_package(r["path"], hdr, pk, dict(man, music_zones="junk", needs_hodmods=[]))
    info = chapterpack.read_manifest(pk)
    ok("junk zones are none", info["music_zones"] == [] and info["needs_hodmods"] == [], info)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
