"""Custom time limit outside the game (part of Enhanced Level Editor Features since 2026-12-06): its built-in .hodmod parses and checks, players can't add one like it, the
watcher sets a chapter's limit in a fake game only over the game's own 1800.0, installed packages are read for their
limits, chapters carry the limit and always need the mod, and a level's build says so. Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_stagetime.py"""
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, hodmod, stagetime, version  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)
from modloader import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def raises(fn, text=""):
    try:
        fn()
    except (hodmod.PatchError, ValueError) as e:
        return text in str(e)
    return False


# ---------------------------------------------------------------- the mod and the format
# (Enhanced Level Editor Features runs it since 2026-12-06: the manifest around a stand-in Jump Boots icon, as
# test_collshapes; the old time-limit.hodmod is no longer built or shipped. Since version 13 the shipped mod is format
# 2, levels.time_limit: the format 1 stage_time block is checked on its last format 1 build)
ELEF = os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod")
ICON = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
        "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS, "output": "icon00_item.dds"},
        "expect_sha256": "0" * 64, "sha256": "1" * 64}
NAMES = list(make_hodmods.jump_boots_files()) + list(make_hodmods.music_zones_files())
m = make_hodmods.stamp_uuids(make_hodmods.collision_shapes_manifest_format1(ICON))
p = hodmod.parse_manifest(m, names=NAMES)
ok("the mod parses with a stage_time block and no groups", p["stage_time"] == {"families": ["harmonyrecomp"]} and not p["groups"]
   and m["id"] == stagetime.MOD_ID == "collision-shapes")
ok("its built file (format 2) has the time limit as levels.time_limit", hodmod.Patch(ELEF).m["mod2"].levels.time_limit is True
   and hodmod.Patch(ELEF).m["stage_time"] is None)
ok("the old mod is no longer built or shipped", not os.path.exists(os.path.join(TOOLS, "modloader", "mods", "time-limit.hodmod"))
   and "time-limit" not in json.load(open(os.path.join(TOOLS, "modloader", "mods", "shipped.json"), encoding="utf-8"))["mods"])
ok("stage_time without the capability is refused",
   raises(lambda: hodmod.parse_manifest(dict(m, needs=[n for n in m["needs"] if n != "stage-time"]), names=NAMES),
          "without naming it in needs"))
ok("the capability without the block is refused",
   raises(lambda: hodmod.parse_manifest({k: v for k, v in m.items() if k != "stage_time"}, names=NAMES), "no stage_time block"))
ok("bad families are refused", raises(lambda: hodmod.parse_manifest(dict(m, stage_time={"families": ["xbox"]}), names=NAMES),
                                      "stage_time"))
ok("extra keys are refused", raises(lambda: hodmod.parse_manifest(dict(m, stage_time={"families": ["harmonyrecomp"], "x": 1}),
                                                                  names=NAMES), "stage_time"))
mods = hodmods.Mods(os.path.join(TOOLS, "modloader", "mods"), tempfile.mkdtemp(), lambda *a: {}, lambda *a: None, lambda c: None)
ok("a player's own mod may not use stage-time", "stage-time" not in mods.allowed({}, builtin=False)
   and "stage-time" in mods.allowed({}, builtin=True))
exe = gamefiles.OLD_EXE   # (what the loader says about the stock v0.6.0 build)
if os.path.isfile(exe):
    f1 = hodmod.Patch(hodmod.build_patch(m, dict(make_hodmods.jump_boots_files(), **make_hodmods.music_zones_files())))
    res = hodmod.check(f1, exe, hodmod.exe_game_data(exe), None, set(hodmod.CAPABILITIES))
    ok("the format 1 build: compatible with the older game, with stage_time in its plan", res["status"] in ("compatible", "potential") and
       res["plan"]["stage_time"] and not res["plan"]["early"], res.get("reason"))
    ok("the loader describes it", any("time limit" in s for s in hodmods.Mods.describe(f1, res["plan"])))
    ok("the format 2 build describes it too", any("time limit" in s for s in hodmods.Mods.describe(hodmod.Patch(ELEF))))
else:
    ok("(no older PC build here: check skipped)", True)


# ---------------------------------------------------------------- the watcher, on a fake game
class FakeGame:
    """Guest memory of a game with a stage manager and a stage list."""

    def __init__(self, stages, current, limit=1800.0, mode=0, const=1800.0):
        self.mem = {}
        self.mgr, lst, names = 0x40B19910, 0x40C00000, 0x40D00000
        self.put32(stagetime.STAGE_MANAGER, self.mgr)
        self.put32(self.mgr + stagetime.OFF_INDEX, current)
        self.put32(self.mgr + stagetime.OFF_LIST, lst)
        self.put32(self.mgr + stagetime.OFF_LIST_END, lst + 4 * len(stages))
        for i, s in enumerate(stages):
            e = 0x40E00000 + 0x40 * i
            self.put32(lst + 4 * i, e)
            self.put32(e + stagetime.ENTRY_NAME, names + 0x20 * i)
            for k, ch in enumerate(s.encode() + b"\0"):
                self.mem[names + 0x20 * i + k] = ch
        self.putf(self.mgr + stagetime.OFF_LIMIT, limit)
        self.put32(stagetime.GAME_MODE, mode)
        self.putf(stagetime.LIMIT_CONST, const)
        self.writes, self.fail = [], False

    def put32(self, a, v):
        for k, b in enumerate(struct.pack(">I", v)):
            self.mem[a + k] = b

    def putf(self, a, v):
        for k, b in enumerate(struct.pack(">f", v)):
            self.mem[a + k] = b

    def limit(self):
        return struct.unpack(">f", self.guest(self.mgr + stagetime.OFF_LIMIT, 4))[0]

    def guest(self, a, n):
        return bytes(self.mem.get(a + k, 0) for k in range(n))

    def write(self, addr, data, code=False):
        if self.fail:
            raise OSError("writing at %X did not hold" % addr)
        a = addr - hodmod.GUEST_BASE
        self.writes.append((a, data))
        for k, b in enumerate(data):
            self.mem[a + k] = b

    def alive(self):
        return True


LIM = {"stage05_00": 720, "stage31_99": 300}
g = FakeGame(["stage00_00", "stage05_00"], 1)
w = stagetime.Watcher(g, LIM)
ok("a stage asking for 12 minutes gets 720.0", w.tick() == ("stage05_00", 720) and g.limit() == 720.0)
ok("written once (its own value is not the game's 1800.0)", w.tick() is None and len(g.writes) == 1)
g.putf(g.mgr + stagetime.OFF_LIMIT, 1800.0)   # (the next start of that stage: the game's own value again)
ok("set again at the stage's next start", w.tick() == ("stage05_00", 720) and len(g.writes) == 2)
g = FakeGame(["stage00_00", "stage05_00"], 0)
ok("a stage without a limit keeps 30:00", stagetime.Watcher(g, LIM).tick() is None and not g.writes)
g = FakeGame(["stage00_00", "stage05_00"], 1, mode=stagetime.SURVIVAL, limit=1800.0)
ok("never in Survival", stagetime.Watcher(g, LIM).tick() is None and not g.writes)
g = FakeGame(["stage00_00", "stage05_00"], 1, limit=180.0)
ok("never over another value (Survival's 180)", stagetime.Watcher(g, LIM).tick() is None and not g.writes)
g = FakeGame(["stage00_00", "stage05_00"], 1, const=900.0)
try:
    stagetime.Watcher(g, LIM).tick()
    ok("another game's clock is refused", False)
except stagetime.GameMismatch:
    ok("another game's clock is refused, nothing written", not g.writes)
g = FakeGame(["stage00_00", "stage05_00"], 1)
g.mem = {k: v for k, v in g.mem.items() if not stagetime.LIMIT_CONST <= k < stagetime.LIMIT_CONST + 4}
g.guest = (lambda orig: (lambda a, n: None if a == stagetime.LIMIT_CONST else orig(a, n)))(g.guest)
w = stagetime.Watcher(g, LIM)
ok("a failed read of the game's constant: nothing yet, no refusal", w.tick() is None and not w.checked and not g.writes)
g = FakeGame(["stage00_00", "stage05_00"], 7)
ok("an index past the list writes nothing", stagetime.Watcher(g, LIM).tick() is None and not g.writes)
g = FakeGame(["stage00_00"], 0)
g.put32(stagetime.STAGE_MANAGER, 0)
ok("a game not that far yet: nothing", stagetime.Watcher(g, LIM).tick() is None and not g.writes)

# The loader's session thread: says how many chapters, sets the limit, says so
g = FakeGame(["stage00_00", "stage05_00"], 1)
sess = hodmod.Session(g, [("time-limit", {"early": [], "early_lib": [], "modules": {}, "stage_time": True})])
sess.stage_limits = dict(LIM)
t = threading.Thread(target=sess._stage_time, args=(["time-limit"],), daemon=True)
t.start()
time.sleep(0.5)
st = sess.status()["time-limit"]
ok("the session sets it and says so", g.limit() == 720.0 and st["state"] == "applied" and "12:00 for stage05_00" in st["msg"]
   and st["needs_loader"], st)
sess.stop.set()
t.join(2)
sess2 = hodmod.Session(FakeGame(["stage00_00"], 0), [("time-limit", {"early": [], "early_lib": [], "modules": {}, "stage_time": True})])
sess2._stage_time(["time-limit"])
ok("with no chapter asking, it says so and stops", "no installed chapter" in sess2.status()["time-limit"]["msg"])
# (Enhanced Level Editor Features carries it for every start since 2026-12-06: its own line stays, and the time limits
# are named only when a chapter has one; a game whose clock doesn't match never fails the rest of the mod)
ELEF_PLAN = {"early": [], "early_lib": [], "modules": {}, "stage_time": True, "features": ["behaviour", "kinds"],
             "files": {"data/gimmick/icon/icon00_item.dds": b""}}
sess3 = hodmod.Session(FakeGame(["stage00_00"], 0), [("collision-shapes", ELEF_PLAN)])
sess3._stage_time(["collision-shapes"])
st = sess3.status()["collision-shapes"]
ok("the merged mod with no chapter asking: its own line only, the loader not needed",
   st["msg"] == "on: the HoD proxy runs it" and st["state"] == "applied" and st["needs_loader"] is False, st)
g = FakeGame(["stage00_00", "stage05_00"], 1)
sess4 = hodmod.Session(g, [("collision-shapes", ELEF_PLAN)])
sess4.stage_limits = dict(LIM)
t = threading.Thread(target=sess4._stage_time, args=(["collision-shapes"],), daemon=True)
t.start()
time.sleep(0.5)
st = sess4.status()["collision-shapes"]
ok("... with one: its line, then the time limit set", st["msg"].startswith("on: the HoD proxy runs it; sets the time limit")
   and "12:00 for stage05_00" in st["msg"] and st["needs_loader"], st)
sess4.stop.set()
t.join(2)
g = FakeGame(["stage00_00", "stage05_00"], 1, const=999.0)
sess5 = hodmod.Session(g, [("collision-shapes", ELEF_PLAN)])
sess5.stage_limits = dict(LIM)
sess5._stage_time(["collision-shapes"])
st = sess5.status()["collision-shapes"]
ok("... another game's clock: the mod stays on, says the time limits can't be set", st["state"] == "applied" and
   "time limits can't be set" in st["msg"] and not g.writes, st)

# ---------------------------------------------------------------- values, projects, installed packages
ok("minutes 3-99 only", stagetime.minutes_ok(3) and stagetime.minutes_ok(99) and not stagetime.minutes_ok(2)
   and not stagetime.minutes_ok(100) and not stagetime.minutes_ok(12.5) and not stagetime.minutes_ok(True))
ok("seconds are whole minutes", stagetime.seconds_ok(720) and not stagetime.seconds_ok(725) and not stagetime.seconds_ok(6000))
ok("a project with it off: 0", stagetime.project_seconds({"time_limit_minutes": 12}) == 0)
ok("a project with it on: seconds", stagetime.project_seconds({"custom_time_limit": True, "time_limit_minutes": 12}) == 720)
ok("on at the game's own 30 minutes (the default): nothing to set", stagetime.project_seconds({"custom_time_limit": True}) == 0)
ok("on and out of range: refused", raises(lambda: stagetime.project_seconds({"custom_time_limit": True, "time_limit_minutes": 120}),
                                          "3 to 99"))

tmp = tempfile.mkdtemp()
try:
    def pkg(folder, stage, n, meta_name, meta):
        d = os.path.join(tmp, folder, "data", "stage")
        os.makedirs(d)
        sd = StageDef(stage, stage.replace("stage", "map"), 1, 0, 0, 0, 0, 0, "BGM_1_1", "")
        open(os.path.join(d, "stage%02d_def.dat" % n), "wb").write(sd.serialize())
        json.dump(meta, open(os.path.join(tmp, folder, meta_name), "w"))
    pkg("HoDMod_05", "stage05_00", 5, "mod.json", {"time_limit": 720})
    pkg("HoDMod_06", "stage06_00", 6, "mod.json", {"time_limit": 725})            # (not whole minutes: ignored)
    pkg("HoDMod_07", "stage07_00", 7, "mod.json", {"time_limit": 1800})           # (the game's own: nothing to do)
    pkg("HoDEditor_31", "stage31_99", 31, "editor_project.json", {"custom_time_limit": True, "time_limit_minutes": 5})
    pkg("HoDEditor_30", "stage30_00", 30, "editor_project.json", {"custom_time_limit": False, "time_limit_minutes": 5})
    pkg("HoDMod_08.abc.old", "stage08_00", 8, "mod.json", {"time_limit": 600})   # (a swapped-out old install)
    got = stagetime.limits_from_content(tmp)
    ok("installed packages' limits by stage", got == {"stage05_00": 720, "stage31_99": 300}, got)
    ok("no folder: none", stagetime.limits_from_content(os.path.join(tmp, "nope")) == {} and stagetime.limits_from_content(None) == {})
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# A level's build and its chapter: the limit is carried, and the chapter always needs the mod
scratch = tempfile.mkdtemp(prefix="stagetime_")
try:
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_99", name="zz_stagetime_test", id="zzstagetime")
    r = build_package.build(dict(lvl, custom_time_limit=True, time_limit_minutes=12), install=False,
                            out_dir=os.path.join(scratch, "a"))
    ok("a level with its limit on: the package needs the mod and says 720 s",
       r.get("needs_hodmods") == ["collision-shapes"] and r.get("time_limit") == 720, (r.get("needs_hodmods"), r.get("time_limit")))
    r0 = build_package.build(dict(lvl, custom_time_limit=False, time_limit_minutes=12), install=False,
                             out_dir=os.path.join(scratch, "b"))
    ok("off: no need, no limit", r0.get("needs_hodmods") == [] and not r0.get("time_limit"))
    try:
        build_package.build(dict(lvl, custom_time_limit=True, time_limit_minutes=200), install=False,
                            out_dir=os.path.join(scratch, "c"))
        ok("out of range: the build refuses", False)
    except ValueError as e:
        ok("out of range: the build refuses", "3 to 99" in str(e), str(e))
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzstagetime", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "time_limit": r["time_limit"],
           "made_with": version.made_with(version.EDITOR, level_format=8)}
    pk = os.path.join(scratch, "t" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    info = chapterpack.read_manifest(pk)
    ok("its .hodchapter carries 720 s, needs the mod, format 8", info["time_limit"] == 720 and
       info["needs_hodmods"] == ["collision-shapes"] and info["format"] == chapterpack.FORMAT_COLLISION,
       (info["time_limit"], info["needs_hodmods"], info["format"]))
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=[]))
    info = chapterpack.read_manifest(pk)
    ok("a limit with the need left out still needs the mod", info["needs_hodmods"] == ["collision-shapes"], info["needs_hodmods"])
    # (a chapter made before 2026-12-06 names the old game mod: by id, or by uuid too; it means Enhanced Level Editor
    # Features, with no re-save)
    from hodlib import levelrefs
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=["time-limit"]))
    info = chapterpack.read_manifest(pk)
    ok("an old chapter that needs time-limit by id: Enhanced Level Editor Features", info["needs_hodmods"] ==
       ["collision-shapes"] and [e["uuid"] for e in info["needs_mods"]] == [levelrefs.ELEF_UUID], info["needs_mods"])
    old_ref = [{"uuid": stagetime.LEGACY_UUID.upper(), "name": "Custom time limit"}]
    chapterpack.export_package(r["path"], hdr, pk, dict(man, needs_hodmods=["time-limit"], needs_mods=old_ref))
    info = chapterpack.read_manifest(pk)
    ok("... and by its uuid: the same", info["needs_hodmods"] == ["collision-shapes"] and
       info["needs_mods"] == [{"uuid": levelrefs.ELEF_UUID, "name": "Enhanced Level Editor Features"}],
       (info["needs_hodmods"], info["needs_mods"]))
    for bad_v in (725, 9000, "720", True, 1800):
        chapterpack.export_package(r["path"], hdr, pk, dict(man, time_limit=bad_v, needs_hodmods=[]))
        info = chapterpack.read_manifest(pk)
        ok("a bad time_limit (%r) is none" % (bad_v,), info["time_limit"] == 0 and info["needs_hodmods"] == [], info)
    # a hand-edited chapter: a mod enemy recipe added after the export, needs_hodmods left out of the manifest
    import zipfile
    hand = os.path.join(scratch, "hand" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, dict(man, time_limit=0, needs_hodmods=[]))
    with zipfile.ZipFile(pk) as zi, zipfile.ZipFile(hand, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            zo.writestr(it, zi.read(it.filename))
        zo.writestr("package/data/enemy/custom_enemies.json", json.dumps({"enemies": [{"base": "mod:zz-fake-mod/DLL_AAAAA"}]}))
    try:
        chapterpack.read_manifest(hand)
        ok("a hand-edited chapter that leaves out a mod enemy's game mod is refused", False)
    except chapterpack.PackError as e:
        ok("a hand-edited chapter that leaves out a mod enemy's game mod is refused",
           "zz-fake-mod" in str(e) and "needs_hodmods" in str(e), str(e))
finally:
    shutil.rmtree(scratch, ignore_errors=True)
# OpenHoD (fork src/hod/stagetime.h): the table its stage start reads in place of the watcher
ok("fork_text: sorted rows under the header", stagetime.fork_text({"stage32_00": 5940, "stage31_99": 300}) ==
   "stagetime 1\nstage31_99 300\nstage32_00 5940\n")
ok("fork_text: no limits, or only the game's own 30:00: no file", stagetime.fork_text({}) == "" and
   stagetime.fork_text(None) == "" and stagetime.fork_text({"stage31_99": 1800}) == "")
for bad_l in ({"stage31_99": 301}, {"stage31_99": 120}, {"stage31_99": 6000}, {"stage31_99": True}, {"stage 31": 300},
              {"": 300}, {"s" * 32: 300}, {7: 300}):
    try:
        stagetime.fork_text(bad_l)
        ok("fork_text refuses %r" % (bad_l,), False)
    except ValueError:
        ok("fork_text refuses %r" % (bad_l,), True)
ok("the loader can name the mod a chapter needs", chapterpack.needable("time-limit").startswith("Enhanced Level Editor Features")
   and chapterpack.needable(stagetime.MOD_ID) == "Enhanced Level Editor Features")

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
