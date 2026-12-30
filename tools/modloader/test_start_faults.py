"""Offline test of six faults of the Mod Loader's Start (modloader.start_setup, write_fork_identity, launch_game,
launch_instance, check_installed): enemy grab switches with no kinds mod on, the Play copy's collision shapes from a mod that
is off, a removed level's chapter number that another chapter has now, a game that ends as it starts, an instance beside a
game that wasn't started from here, and an installed level with a damaged mod.json. An OpenHoD copy is a stand-in exe beside a
stamp (openhod.json), the game mods that are on are made up, every folder is a temporary one, no game is started.

  .venv/Scripts/python.exe -I tools/modloader/test_start_faults.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
import types
import zipfile
import _winapi

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import chapterpack, enemygrab, forkidentity, gamepaths, identity, kinds, nextchapter, procs, skeletons, things  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import gamesettings, hodmods, modloader as ml  # noqa: E402

RESULTS = []
TOP = tempfile.mkdtemp(prefix="start_faults_")
FEATURES = ("content-rows behaviour boss-rules enemy-paths gimmick-tags menu-icons chapters-99 ids game-api water-hazard "
            "collision-stage-shapes collision-cell-shapes kinds kinds2 kinds3 kinds4 gates boss labels stage-time text-keys "
            "level-scripts direct-play enemy-grab boss-rooms music-zones skeletons-go-on next-chapter maker-objects").split()
ELEF, MINE = kinds.legacy_uuid(), "aaaaaaaa-1111-4111-8111-111111111111"   # Enhanced Level Editor Features; a shapes mod
HALF, OWN = kinds.ELEF_SHAPES[0]["id"], "own-block"
C1, C2 = sorted(kinds.ALLOC_CODES)[-2:]
LEVEL, GONE, OTHER, FREE = ("%d%d" % (k, k) * 4 + "-%s-4%s-8%s-%s" % (str(k) * 4, str(k) * 3, str(k) * 3, str(k) * 12) for k in (4, 5, 6, 7))
GRAB = {"normal": {"enemies": [{"name": "zombi", "x": 100, "y": 200, "grab": "no"}]}}
GRAB_TEXT = "kinds 1\nplace stage23_00 100 200 zombi no\n"
GRAB_NOTE = "Enemy grab switches (Can be grabbed) left out"


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def run(test):
    """One test; an exception is a failure, and the others still run."""
    print("-- " + (test.__doc__ or test.__name__))
    try:
        test()
    except Exception:  # noqa: BLE001
        check(False, test.__name__, traceback.format_exc()[-900:])


def refused(fn):
    try:
        fn()
    except chapterpack.PackError as e:
        return str(e)
    return ""


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def on(mid, uuid, title, features, k=None, **plan):
    """A game mod that is on, as HODMODS.before_start gives it."""
    m = {"uuid": uuid, "behaviour": {"kinds": k} if k else {}, "text_keys": {"hello": {"en": "Hello"}}}
    return {"id": mid, "uuid": uuid, "title": title, "patch": types.SimpleNamespace(uuid=uuid, m=m),
            "check": {"plan": dict({"features": list(features)}, **plan)}}


def shapes_mod(*features):
    """A mod with one collision shape of its own."""
    return on("my-shapes", MINE, "My shapes", ("kinds",) + features, kinds.parse_block({"collision_shapes": [
        {"id": OWN, "name": "Own block", "kind": "solid", "rects": [[0, 0, 16, 8]]}]}))


class Site:
    """The Mod Loader on empty temporary folders with a stand-in OpenHoD copy; `act`: the game mods that are on."""
    count = 0

    def __init__(self, act=(), without=(), fork=True, **stamp):
        Site.count += 1
        root = os.path.join(TOP, "s%d" % Site.count)
        self.data, self.game, self.content = (os.path.join(root, n) for n in ("loader_data", "game", "content"))
        self.exe = os.path.join(self.game, "harmonyrecomp.exe")
        write(self.exe, b"MZ stand-in")
        write(os.path.join(self.game, "harmonyrecomp.toml"), b"")
        if fork:
            write(os.path.join(self.game, "openhod.json"), json.dumps(dict(
                {"openhod": 1, "hodfork": 1, "version": "test", "mod_host_api": 2, "marks": [],
                 "features": [f for f in FEATURES if f not in without]}, **stamp)).encode())
        self.cfg = {"exe": self.exe, "content_root": self.content}
        for d in (self.data, ml.marketplace(self.cfg), ml.headers_dir(self.cfg), os.path.join(root, "nomods")):
            os.makedirs(d)
        ml.DATA = self.data
        ml.WAIT_NOTE, ml.EDITOR_CHANGED = os.path.join(self.data, "start_wait.json"), os.path.join(self.data, "editor_changed.json")
        ml.AOT_CACHE, ml.SHARED_PARTS = os.path.join(self.data, "aotcache"), os.path.join(self.data, "shared_parts")
        ml.HODMODS = hodmods.Mods(os.path.join(root, "nomods"), self.data, ml._load, ml._store, lambda cfg: None,
                                  lambda c: ml.marketplace(c) if c.get("content_root") else None, lambda c: ml.save_folders(c))
        ml.HODMODS.before_start = lambda cfg, running, saved=None: list(act)
        ml._store("config.json", self.cfg)

    def package(self, name, pkg, info, chapter=40, note=None):
        """An installed level: its stage definition, header and description -> its folder."""
        d, stage = os.path.join(ml.marketplace(self.cfg), name), "stage%02d_00" % pkg
        sd = StageDef(stage, stage.replace("stage", "map", 1), chapter, chapterpack.text_bank(pkg), 0, 0, 0, 0, "BGM_1_1", "")
        write(os.path.join(d, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
        write(os.path.join(d, "data", "stage", "stage%02d_def.dat" % pkg), sd.serialize())
        write(os.path.join(ml.headers_dir(self.cfg), name + ".header"), chapterpack.make_header(b"\0" * chapterpack.HEADER_SIZE, name, "x"))
        if info is not None:
            write(os.path.join(d, note or ("editor_project.json" if name.startswith("HoDEditor") else "mod.json")), json.dumps(info).encode())
        return d

    def start(self, **kw):
        return ml.start_setup(self.cfg, **kw)

    def kind(self, name):
        """A kind file of the last start, or None."""
        p = os.path.join(ml.HODMODS.feature_root(), "kinds", name)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as f:
            return f.read()


def hub(st):
    return (st["env"].get("HOD_FEATURES") or "").split(",")


# ================================================================ 1. enemy grab switches
def test_grab():
    """enemy grab switches (Can be grabbed)"""
    for what, act in (("no game mod on", ()), ("a kinds mod on", (shapes_mod(),))):
        s = Site(act)
        s.package("HoDEditor_23", 23, dict(GRAB, id="lv"))
        st = s.start()
        check(s.kind(enemygrab.FILE) == GRAB_TEXT, what + ": kinds\\enemy_grab.txt has the level's row, once", s.kind(enemygrab.FILE))
        check(hub(st).count(enemygrab.HUB_ID) == 1 and st["env"].get("HOD_FEATURE_DATA") == ml.HODMODS.feature_root(), "  HOD_FEATURES names it once, with the folder", st["env"])
        check(len([k for k in st["kinds"] if k.startswith(enemygrab.FILE)]) == 1 and not any(GRAB_NOTE in n for n in st["save_notes"]), "  one summary line, no note", (st["kinds"], st["save_notes"]))
        s = Site(act, without=("enemy-grab",))
        s.package("HoDEditor_23", 23, dict(GRAB, id="lv"))
        st = s.start()
        check(s.kind(enemygrab.FILE) is None and enemygrab.HUB_ID not in hub(st), "  a build without enemy grab: no file, not named", hub(st))
        check(len([n for n in st["save_notes"] if GRAB_NOTE in n]) == 1, "  and one note says so", st["save_notes"])
    s = Site()
    s.package("HoDMod_23", 23, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "enemy_grab": [{"x": 100, "y": 200, "name": "zombi", "grab": "no"}]})
    s.start()
    check(s.kind(enemygrab.FILE) == GRAB_TEXT, "an installed level's (mod.json), no game mod on: the same", s.kind(enemygrab.FILE))
    s = Site()
    s.package("HoDEditor_23", 23, {"id": "lv"})
    st = s.start()
    check(s.kind(enemygrab.FILE) is None and enemygrab.HUB_ID not in hub(st), "a level without switches: no file")


def test_next_chapter():
    """a chapter that leads into another (hodlib/nextchapter.py)"""
    other = "11111111-2222-4333-8444-555555555555"
    lead = lambda u, name="Tower": {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "next_chapter": {"uuid": u, "name": name}}  # noqa: E731
    said = lambda st: [n for n in st.get("save_notes") or [] if "into" in n]  # noqa: E731
    for what, act in (("no game mod on", ()), ("a kinds mod on", (shapes_mod(),))):
        s = Site(act)
        s.package("HoDMod_23", 23, lead(other))
        s.package("HoDMod_24", 24, {"uuid": other, "title": "Tower", "installed_chapter": 41})
        st = s.start()
        check(s.kind(nextchapter.FILE) == "next_chapter 1\nstage23_00 %s\n" % other, "%s: the file names stage and chapter" % what, s.kind(nextchapter.FILE))
        check(not said(st), "  no note: it is installed", st.get("save_notes"))
    for u, note in ((other, True), (LEVEL, False), (identity.official("chapter", 3), False)):
        s = Site()
        s.package("HoDMod_23", 23, lead(u))
        st = s.start()
        check(u in (s.kind(nextchapter.FILE) or ""), "%s: in the file" % u, s.kind(nextchapter.FILE))
        check([("Cave" in n and "Tower" in n and "isn't installed" in n) for n in said(st)] == [True] * note, "  a note only when it is missing", st.get("save_notes"))
    # (the editor's Play copy: "This level again" needs no installed level, and the copy is none for another level)
    s = Site()
    s.package("HoDEditor_23", 23, dict(lead(LEVEL), id="lv"))
    st = s.start()
    check(s.kind(nextchapter.FILE) == "next_chapter 1\nstage23_00 %s self\n" % LEVEL and not said(st), "a Play copy that starts again", (s.kind(nextchapter.FILE), st.get("save_notes")))
    for script, line in (("hod.next_chapter('%s')" % LEVEL, "next_chapter 1\nstage23_00 %s own\n" % LEVEL), ("hod.clear_stage()", None)):
        s = Site()
        s.package("HoDEditor_23", 23, {"id": "lv", "uuid": LEVEL, "level_script": script})
        st = s.start()
        check(s.kind(nextchapter.FILE) == line and not said(st), "a Play copy whose script says %s" % script[:16], s.kind(nextchapter.FILE))
    s = Site()
    s.package("HoDMod_24", 24, dict(lead(LEVEL), uuid=other, title="Cave"))
    s.package("HoDEditor_23", 23, {"id": "lv", "uuid": LEVEL})
    check(len(said(s.start())) == 1, "a level that leads into one that was only played: the note")
    s = Site(without=(nextchapter.FEATURE,))
    s.package("HoDMod_23", 23, lead(other))
    st = s.start()
    check(s.kind(nextchapter.FILE) is None and len(said(st)) == 1 and "newer OpenHoD" in said(st)[0], "an older OpenHoD: it starts, with a note", st.get("save_notes"))
    for junk in (35, "35", {"uuid": "35"}, None):
        s = Site()
        s.package("HoDMod_23", 23, dict(lead(other), next_chapter=junk))
        check(not said(s.start()) and s.kind(nextchapter.FILE) is None, "%r: no file" % (junk,))


def test_things():
    """a level's own things to pick up, throw and break (hodlib/things.py)"""
    level = {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "pick_up_things": True}

    def behaviour(s):
        d = os.path.join(ml.HODMODS.feature_root(), "behaviour")
        return {n: open(os.path.join(d, n, "main.lua"), encoding="utf-8").read() for n in (os.listdir(d) if os.path.isdir(d) else ()) if os.path.isfile(os.path.join(d, n, "main.lua"))}
    s = Site()
    s.package("HoDMod_23", 23, level)
    st = s.start()
    got = [lua for lua in behaviour(s).values() if "PICK_UP = true" in lua]
    check(len(got) == 1 and "level-" in st["env"].get("HOD_BEHAVIOUR", ""), "its script is written and named to the game", (list(behaviour(s)), st["env"].get("HOD_BEHAVIOUR")))
    s = Site(without=(things.FEATURE,))
    s.package("HoDMod_23", 23, level)
    why = refused(s.start)
    check("needs a newer OpenHoD" in why and "Update OpenHoD" in why, "an older OpenHoD: not started, and why", why)
    for junk in (False, 1, "yes", None):
        s = Site(without=(things.FEATURE,))
        s.package("HoDMod_23", 23, dict(level, pick_up_things=junk))
        check(not refused(s.start) and not behaviour(s), "%r: nothing, on an older OpenHoD too" % (junk,), list(behaviour(s)))


def test_skeletons():
    """a stage that goes on when every player is a skeleton (hodlib/skeletons.py)"""
    level = {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "skeletons_go_on": True}
    for what, act in (("no game mod on", ()), ("a kinds mod on", (shapes_mod(),))):
        for name, info in (("HoDMod_23", level), ("HoDEditor_23", {"id": "lv", "skeletons_go_on": True})):
            s = Site(act)
            s.package(name, 23, info)
            st = s.start()
            check(s.kind(skeletons.FILE) == "skeletons 1\nstage23_00\n", "%s, %s: the file names its stage" % (what, name), s.kind(skeletons.FILE))
            check(len([k for k in st["kinds"] if k.startswith(skeletons.FILE)]) == 1 and
                  st["env"].get("HOD_FEATURE_DATA") == ml.HODMODS.feature_root(), "  one summary line, the folder set", (st["kinds"], st["env"]))
            s = Site(act, without=(skeletons.FEATURE,))
            s.package(name, 23, info)
            why = refused(s.start)
            check("needs a newer OpenHoD" in why and "Update OpenHoD" in why, "  an older OpenHoD: not started, and why", why)
    play = {"id": chapterpack.EDITOR_TEST_ID, "skeletons_go_on": True}
    s = Site(without=(skeletons.FEATURE,))
    s.package("HoDEditor_31", 31, play)
    st = s.start()
    check(s.kind(skeletons.FILE) is None and any("needs a newer OpenHoD" in n for n in st["save_notes"]),
          "a leftover Play copy on an older OpenHoD: a note, the start goes on", st["save_notes"])
    check("needs a newer OpenHoD" in refused(lambda: ml.start_setup(s.cfg, check_needs=False)), "  its own Play is refused")
    s.package("HoDMod_23", 23, level)
    check("Cave" in refused(s.start), "  a real level beside it: not started")
    for junk in (False, 1, "yes", None):
        s = Site()
        s.package("HoDMod_23", 23, dict(level, skeletons_go_on=junk))
        s.start()
        check(s.kind(skeletons.FILE) is None, "%r: no file" % (junk,), s.kind(skeletons.FILE))
        s = Site(without=(skeletons.FEATURE,))
        s.package("HoDMod_23", 23, dict(level, skeletons_go_on=junk))
        check(not refused(s.start), "  and an older OpenHoD starts")


# ================================================================ 2. collision shapes of a mod that is off
LOST = "its collision shapes from a game mod that is not on are left out this start"


def test_shapes():
    """collision shapes of a game mod that is off"""
    room = [{"room": 1, "code": C1, "mod": MINE, "shape": OWN}, {"room": 2, "code": C2, "mod": ELEF, "shape": HALF}]
    cells = {"w": 80, "h": 45, "cells": [[1, 1, MINE, OWN], [2, 1, ELEF, HALF]]}

    def level(name, pid, act=None, start=None, **info):
        """-> (what refused the start, its notes about shapes, collision_shapes.txt)"""
        s = Site((shapes_mod(),) if act is None else act)
        s.package(name, 31, dict({"id": pid, "title": "Cave", "uuid": LEVEL, "installed_chapter": 40}, **info))
        got = {}
        said = refused(lambda: got.update(s.start(**(start or {}))))
        return said, [n for n in got.get("save_notes") or [] if LOST in n], s.kind(kinds.FILES["collision_shapes"]) or ""
    play = ("HoDEditor_31", chapterpack.EDITOR_TEST_ID)
    both = level(*play, act=(shapes_mod(), on("collision-shapes", ELEF, "ELEF", ("kinds",), kinds.legacy_block())), collision_shapes=room)[2]
    check("room 1" in both and "room 2" in both and HALF in both, "(both mods on: both rooms are in the file)", both[-300:])
    for what, info in (("rooms' shapes", {"collision_shapes": room[1:]}), ("per-cell shapes", {"collision_cells": dict(cells, cells=cells["cells"][1:])})):
        said, notes, text = level(*play, **info)
        check(not said and len(notes) == 1 and HALF not in text, "the Play copy, %s all of a mod that is off: it starts, one note, none in the file" % what, (said, notes))
        for name, pid in (("HoDEditor_31", "lv"), ("HoDMod_31", "lv")):
            said, _n, _t = level(name, pid, **info)
            check("which is not on" in said and HALF in said, "  an installed level (%s): refused" % name, said)
            said, notes, text = level(name, pid, start={"allow_unmet": True}, **info)
            check(not said and len(notes) == 1 and HALF not in text, "  with allow_unmet: it starts, one note", (said, notes))
        said, _n, _t = level(*play, start={"check_needs": False}, **info)
        check("which is not on" in said, "  the level editor's own Play still refuses", said)
    said, notes, text = level(*play, collision_shapes=room)
    check(not said and len(notes) == 1 and "room 1" in text and OWN in text and "room 2" not in text and HALF not in text,
          "a level that mixes them: the room of the mod that is on stays, the other's is left out", (said, notes, text[-300:]))
    said, notes, text = level(*play, collision_cells=cells)
    alone = level(*play, collision_cells=dict(cells, cells=cells["cells"][:1]))
    check(not said and len(notes) == 1 and OWN in text and HALF not in text and not alone[1] and text == alone[2],
          "per cell too: the file is that of the level with only the first mod's cells", (said, notes, text[-300:]))


# ================================================================ 3. chapter numbers of levels taken out
def test_identity():
    """a removed level's chapter number in hodmods\\identity.txt"""
    s = Site()
    identity.Catalog.update(os.path.join(s.data, "identity.json"), lambda c: c.other.update(numbers={
        "chapter": {GONE: 32, OTHER: 20, FREE: 45, LEVEL: 41}, "package": {}}))
    s.package("HoDEditor_31", 31, {"id": chapterpack.EDITOR_TEST_ID, "uuid": LEVEL}, 32)    # (the Play copy at the number GONE had)
    s.package("SomeOtherDLC_23", 23, None, 20)                                              # (put there by hand, at OTHER's)
    s.package("HoDMod_24", 24, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 41}, 41)

    def chapters():
        with open(forkidentity.path_for(s.exe), encoding="utf-8") as f:
            return sorted((int(c[1]), c[2]) for c in (ln.split() for ln in f) if c and c[0] == "chapter")
    ml.write_fork_identity(s.exe, ml.packages(s.cfg))
    check((32, GONE) not in chapters() and (20, OTHER) not in chapters(), "a number another chapter has now is not written for the removed level", chapters())
    check((41, LEVEL) in chapters(), "a level that is still installed keeps its number")
    check((45, FREE) in chapters(), "a number nothing has now is kept for the removed level")
    shutil.rmtree(os.path.join(ml.marketplace(s.cfg), "SomeOtherDLC_23"))
    ml.write_fork_identity(s.exe, ml.packages(s.cfg))
    check((20, OTHER) in chapters() and (32, GONE) not in chapters(), "that chapter taken out again: the number is the removed level's again", chapters())


# ================================================================ 4. a game that ends as it starts
DLL_MISSING = 0xC0000135


class Clock:
    """time for _watch_loop: a sleep takes no time."""
    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


def test_watch_loop():
    """the start check while no game runs"""
    def watch(*ended, running=lambda: False, limit=900):
        clock, real = Clock(), ml.time
        ml.time = clock
        ml._launch_set(state="starting", msg="")
        try:
            ml._watch_loop([], {}, {}, set(), 5, 10, TOP, clock.now, limit, 2.0, running, lambda: [], lambda: None, *ended)
        finally:
            ml.time = real
        return ml.LAUNCH["state"], ml.LAUNCH["msg"], clock.now - 1000
    for code, text in ((DLL_MISSING, "0xC0000135"), (DLL_MISSING - (1 << 32), "0xC0000135"), (0, "exit code 0)"), (3, "exit code 3)")):
        state, msg, took = watch(lambda: code)   # noqa: B023
        check(state == "error" and text in msg and took <= 2, "ended with %d: said at the first look, with the code" % code, (state, msg, took))
    codes = [None, None, None, DLL_MISSING]
    state, msg, took = watch(lambda: codes.pop(0))
    check(state == "error" and "0xC0000135" in msg and took == 8, "ended at the fourth look: said then", (state, msg, took))
    for what, args in (("a game that hasn't ended", (lambda: None,)), ("another game (nothing is known of its end)", ())):
        state, msg, took = watch(*args)
        check(state == "error" and "within 3 minutes" in msg and 180 < took <= 184, "%s: 3 minutes are waited" % what, (state, msg, took))
    seen = [True, False]
    state, msg, took = watch(lambda: 0, running=lambda: seen.pop(0))
    check(state == "closed" and took == 4, "a game that ran and was closed: said as closed, not as an error", (state, msg, took))


class Proc:
    """The stand-in for a started game."""
    pid = 4242424

    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code

    def wait(self):
        while self.code is None:
            time.sleep(0.05)
        return self.code


def test_launch():
    """Start with a game that ends as it starts (a missing DLL), and again"""
    s = Site(game_api=[1, 26], direct_play=1)
    started, pipes = [], []

    def fake(cmd, **kw):   # (the read end of the token pipe is kept, as the game keeps it)
        me = _winapi.GetCurrentProcess()
        pipes.append(_winapi.DuplicateHandle(me, int(kw["env"]["HOD_API_TOKEN_PIPE"]), me, 0, False, 2))
        started.append(Proc(None if len(started) == 0 else DLL_MISSING))
        if len(started) == 1:
            threading.Timer(1.0, setattr, (started[0], "code", DLL_MISSING)).start()
        return started[-1]
    real = procs.start_detached, gamesettings.save_place, ml.start_save_backup
    procs.start_detached, gamesettings.save_place, ml.start_save_backup = fake, lambda exe, data=None: (s.content, "named", None), lambda cfg: []
    ml.HODMODS.after_start = lambda *a: None
    try:
        for k, when in ((1, "after a second"), (2, "at once")):
            said = refused(ml.launch_game)
            check(not said and len(started) == k and ml._LAST_START.get("proc") is started[-1], "start %d, a game that ends %s: it is started, and its process known" % (k, when), said)
            ml._WATCHER.join(15)
            check(not ml._WATCHER.is_alive() and ml.LAUNCH["state"] == "error" and "0xC0000135" in ml.LAUNCH["msg"], "  the check ends in seconds and says the code", dict(ml.LAUNCH))
            if ml._WATCHER.is_alive():
                break
    finally:
        procs.start_detached, gamesettings.save_place, ml.start_save_backup = real
        for h in pipes:
            _winapi.CloseHandle(h)


# ================================================================ 5. an instance beside another game
def test_instance():
    """Start Instance 2 when the game started here has ended and another one runs"""
    def ask(fork, proc):
        s = Site(fork=fork)
        ml.game_running = lambda: True
        # (the last answer before anything is made: a start of another program than harmonyrecomp.exe)
        ml._LAST_START.clear()
        ml._LAST_START.update(cmd=["launcher.exe"], env={}, exe=s.exe, content_root=s.content, act=[], **proc)
        try:
            said = refused(lambda: ml.launch_instance(2))
        finally:
            ml.game_running = lambda: False
            ml._LAST_START.clear()
        return said, os.path.exists(os.path.join(s.data, "instances"))
    said, made = ask(True, {"proc": Proc(0)})
    check("was not started from here" in said and not made, "refused, with why, and nothing is made", (said, made))
    for what, fork, proc in (("the game started here still runs", True, {"proc": Proc()}), ("its process isn't known", True, {"proc": None}),
                             ("no process noted", True, {})):
        said, _m = ask(fork, proc)
        check("instances need the game program itself" in said, what + ": not refused for that", said)


# ================================================================ 6. a damaged mod.json
def test_mod_json():
    """an installed level whose mod.json is damaged"""
    info = {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "needs_hodmods": ["collision-shapes"], "time_limit": 600}
    whole = json.dumps(info).encode()
    for what, raw in (("whole", whole), ("cut off half way", whole[:len(whole) // 2]), ("empty", b""), ("missing", None)):
        s = Site()
        p = os.path.join(s.package("HoDMod_24", 24, info), "mod.json")
        os.remove(p)
        if raw is not None:
            write(p, raw)
        problems, expect = ml.check_installed(s.cfg)
        if raw == whole:
            check(not problems and [e["name"] for e in expect] == ["HoDMod_24"], "whole: no problem", problems)
        else:
            check(len(problems) == 1 and "HoDMod_24" in problems[0] and "mod.json" in problems[0] and "install it again" in problems[0] and not expect, what + ": reported", problems)
            said = refused(ml.launch_game)
            check("mod.json" in said, "  and Start refuses with it", said)
    s = Site()
    s.package("HoDEditor_31", 31, None)
    problems, expect = ml.check_installed(s.cfg)
    check(not problems and [e["name"] for e in expect] == ["HoDEditor_31"], "a level editor package without one is no problem", problems)
    os.remove(os.path.join(ml.headers_dir(s.cfg), "HoDEditor_31.header"))
    check(len(ml.check_installed(s.cfg)[0]) == 1, "(its missing header still is)")


def test_twins():
    """two things in the game with one number (a save zip brought one of them)"""
    a, b, c = (identity.mint() for _ in range(3))
    s = Site()
    s.package("HoDMod_21", 21, {"uuid": a, "title": "Cave", "installed_chapter": 12}, chapter=12)
    s.package("HoDMod_22", 22, {"uuid": b, "title": "Tower", "installed_chapter": 12}, chapter=12)
    problems, _expect = ml.check_installed(s.cfg)
    check(problems == ["Cave and Tower are both chapter 12: take one of the two out"], "one chapter number: both are named", problems)
    said = refused(ml.launch_game)
    check("Cave and Tower are both chapter 12" in said and "identity.txt" not in said, "  and Start says so", said)
    s = Site()
    s.package("HoDMod_20", 20, {"uuid": a, "title": "Cave", "installed_chapter": 12}, chapter=12)
    s.package("HoDMusic_20", 20, {"uuid": b, "title": "Songs"})
    problems, _expect = ml.check_installed(s.cfg)
    check(problems == ["Cave and Songs both have the package number 20: take one of the two out"], "one package number: both are named", problems)
    s = Site()   # (what starts today goes on starting)
    s.package("HoDMod_20", 20, {"uuid": a, "title": "Cave", "installed_chapter": 12}, chapter=12)
    s.package("HoDMod_21", 21, {"uuid": a, "title": "Cave", "installed_chapter": 13}, chapter=13)
    s.package("HoDMod_22", 22, {"title": "No uuid", "installed_chapter": 12}, chapter=12)
    s.package("HoDEditor_31", 31, {"id": "lv", "uuid": a, "title": "Cave"}, chapter=12)
    s.package("HoDMusic_45", 45, {"uuid": c, "title": "Songs"})
    problems, _expect = ml.check_installed(s.cfg)
    refusal = refused(lambda: ml.write_fork_identity(s.exe, ml.packages(s.cfg)))
    check(not problems and not refusal, "what the start itself doesn't refuse is no problem here", (problems, refusal))


# ================================================================ 7. a header that is missing or damaged
def test_headers():
    """an installed package whose header is missing or damaged"""
    s = Site()
    hd = ml.headers_dir(s.cfg)
    s.package("HoDMod_24", 24, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "time_limit": 600})
    s.package("HoDEditor_31", 31, None, chapter=41)
    for name, pkg, title in (("HoDMusic_45", 45, "Songs"), ("HoDGameMod_42", 42, "Rod")):
        d = os.path.join(ml.marketplace(s.cfg), name)
        write(os.path.join(d, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
        write(os.path.join(d, "mod.json"), json.dumps({"title": title}).encode())
        write(os.path.join(hd, name + ".header"), chapterpack.make_header(b"\0" * chapterpack.HEADER_SIZE, name, "x"))
    names = ["HoDEditor_31", "HoDGameMod_42", "HoDMod_24", "HoDMusic_45"]
    check(not ml.check_installed(s.cfg)[0] and ml.bad_headers(s.cfg) == [] and ml.fix_headers(s.cfg) == {"fixed": [], "problems": []}, "all whole: nothing to say")
    size = chapterpack.HEADER_SIZE
    for what, raw in (("empty", b""), ("cut off", b"\1" * 200), ("zeros", bytes(size)), ("missing", None)):
        for n in names:
            os.remove(os.path.join(hd, n + ".header"))
            if raw is not None:
                write(os.path.join(hd, n + ".header"), raw)
        problems = ml.check_installed(s.cfg)[0]
        word = "missing" if raw is None else "damaged"
        check(len(problems) == 4 and all("header is " + word in p for p in problems), what + ": each is reported", problems)
        got = ml.fix_headers(s.cfg)
        check(sorted(got["fixed"])[-2:] == ["Rod", "Songs"] and "Cave" in got["fixed"] and len(got["fixed"]) == 4 and not got["problems"], "  put right", got)
        check(not ml.check_installed(s.cfg)[0] and not ml.bad_headers(s.cfg), "  and nothing is reported any more")
    said = {}
    for n in names:
        with open(os.path.join(hd, n + ".header"), "rb") as f:
            b = f.read()
        said[n] = (b[0x108:0x108 + 42].rstrip(b"\0").decode(), b[8:264].decode("utf-16-be").rstrip("\0").split(": ")[0])
    one = Site()   # (alone: a look and a start take out the package of a mod that is off)
    one.package("HoDMod_24", 24, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "time_limit": 600})
    write(os.path.join(ml.headers_dir(one.cfg), "HoDMod_24.header"), b"")
    check("header is damaged" in refused(ml.launch_game), "Start refuses with it")
    check(ml.state(False, False)["bad_headers"] == [{"name": "HoDMod_24", "title": "Cave"}], "the page hears of it")
    check(said == {"HoDEditor_31": ("HoDEditor_31", "HoD Editor"), "HoDGameMod_42": ("HoDGameMod_42", "HoD Game Mod"),
                   "HoDMod_24": ("HoDMod_24", "HoD Mod"), "HoDMusic_45": ("HoDMusic_45", "HoD Music")}, "each names its folder and is titled as its install does", said)
    p = os.path.join(TOP, "from.hodchapter")   # (a chapter's own file gives the same header an install gives)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("package.header", b"\7" * size)
    s.package("HoDMod_24", 24, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "time_limit": 600, "source": p})
    write(os.path.join(hd, "HoDMod_24.header"), b"")
    ml.fix_headers(s.cfg)
    with open(os.path.join(hd, "HoDMod_24.header"), "rb") as f:
        check(f.read() == chapterpack.make_header(b"\7" * size, "HoDMod_24", "HoD Mod: Cave"), "a chapter whose file is there: the header of that file")


# ================================================================ a feature left off
def test_thin_floors():
    """a level installed before: its enemy over a jump-through platform is put where it stands, and the level's rules find it there"""
    from hodlib import customenemies, enemypaths, scriptenemies
    from hodlib.bossrooms import FILE as ROOMS
    from hodlib.bossrules import FILE as RULES
    from hodlib.stage import Enemy, Hit2, SetFile
    s, at = Site((on("collision-shapes", ELEF, "ELEF", ("kinds",), kinds.legacy_block()),)), {"x": 96, "y": 159, "name": "*"}   # (1 px over the platform)
    path = {"id": 1, "points": [[20, 100], [90, 100]], "mode": "loop", "speed": 60, "pause": 0, "resume": True}
    d = s.package("HoDMod_23", 23, {"uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "needs_hodmods": ["collision-shapes"],
                                    "boss_rules": [dict(at, kind="need"), dict(at, kind="need", name="zombi"), dict(at, kind="gate", gate=3)],
                                    "boss_rooms": [{"room": 2, "bind": [at]}], "enemy_grab": [dict(at, grab="no")],
                                    "enemy_paths": {"paths": [dict(path, layer=n) for n in ("normal", "hard")], "links": [dict(at, path=1)]}})
    cells = [[0x0100] * 20 for _ in range(20)]
    cells[10][3] = 0x0121
    write(os.path.join(d, "data", "stage", "stage23_00_hit.hit2"), Hit2(20, 20, cells, []).serialize(recompute_rooms=False))
    sets = [os.path.join(d, "data", "stage", "stage23_00_set%s.dat" % h) for h in ("", "_hard")]
    for p in sets:
        write(p, SetFile(players=[(10, 10)], enemies=[Enemy(96, 159, "DLL_Abcde"), Enemy(96, 159, "zombi")]).serialize())
    write(os.path.join(d, *customenemies.RECIPE.split("/")), json.dumps({"enemies": [], "installed": {"package": 23, "enemies": [{"id": "a", "game_name": "DLL_Abcde", "script": True}]}}).encode())
    write(os.path.join(d, scriptenemies.FILE), json.dumps({"v": 1, "enemies": [{"uuid": OTHER, "id": "a", "record": "DLL_Abcde", "box": [-10, -30, 10, 11], "gravity": True}]}).encode())
    problems, _expect = ml.check_installed(s.cfg)
    now = [[(e.y, e.name) for e in SetFile.parse(open(p, "rb").read()).enemies] for p in sets]
    check(not problems and now == [[(148, "DLL_Abcde"), (159, "zombi")]] * 2, "a start puts it 12 px over the platform", (problems, now))
    s.start()
    files = {n: [ln for ln in (s.kind(n) or "").splitlines() if " 96 " in ln] for n in (RULES, ROOMS, enemygrab.FILE, enemypaths.FILE)}
    check(files == {RULES: ["need stage23_00 96 148 *", "need stage23_00 96 159 zombi", "gate stage23_00 96 148 * 3"], ROOMS: ["bind stage23_00 2 96 148 *"],
                    enemygrab.FILE: ["place stage23_00 96 148 * no"], enemypaths.FILE: ["path stage23_00 96 148 * 1"]}, "  and what must be beaten, a switch's group, a boss room, a path and a grab switch name it there", files)


def test_left_off():
    """a feature this build doesn't run, whose mod is the only kinds mod"""
    text_mod = on("words", OTHER, "Words", (), fork_text_keys=True)
    for what, act, stays in (("its mod goes out", (shapes_mod("pad-message-box"), text_mod), False),
                             ("another kinds mod stays", (shapes_mod("pad-message-box"), on("collision-shapes", ELEF, "ELEF", ("kinds",), kinds.legacy_block()), text_mod), True)):
        s, shape = Site(act), (ELEF, HALF) if stays else (MINE, OWN)
        s.package("HoDMod_23", 23, {"collision_shapes": [{"room": 1, "code": C1, "mod": shape[0], "shape": shape[1]}],
                                    "uuid": LEVEL, "title": "Cave", "installed_chapter": 40, "time_limit": 600,
                                    "enemy_grab": [{"x": 100, "y": 200, "name": "zombi", "grab": "no"}]})
        st = s.start()
        ids = [m["id"] for m in st["act"]]
        check("pad-message-box" in st["off"] and "my-shapes" not in ids and "words" in ids, "(%s: %s)" % (what, ids), st["off"])
        check(s.kind("text_keys.txt") and "Hello" in s.kind("text_keys.txt"), "  the other mod's text keys stay", s.kind("text_keys.txt"))
        check(LEVEL in (s.kind("stage_fp.txt") or ""), "  the levels' stage fingerprints stay", s.kind("stage_fp.txt"))
        check(s.kind(enemygrab.FILE) == GRAB_TEXT and enemygrab.HUB_ID in hub(st), "  the enemy grab file stays, named", (s.kind(enemygrab.FILE), hub(st)))
        check(bool(s.kind(kinds.FILES["collision_shapes"])) == stays, "  the kinds mods' own file %s" % ("stays" if stays else "goes"), s.kind(kinds.FILES["collision_shapes"]))
        check(("kinds" in st["feats"]) == stays, "  and so does their feature", st["feats"])
        named = {k.split(":")[0] for k in st["kinds"]}
        check({"text_keys.txt", "stage_fp.txt", enemygrab.FILE} <= named and ("kinds" in named) == stays, "  the start's summary names what is there", st["kinds"])


def test_left_out_modules():
    """the start check names the modules the game could not run"""
    entries = [(c, "ch%d" % c) for c in range(1, 7)] + [(40, "cave")]

    def watch(text, want):
        clock, real, last, data = Clock(), ml.time, dict(ml._LAST_START), ml.DATA
        ml.time, ml.DATA = clock, os.path.join(TOP, "Jörg 김 [PC]")
        log = ml.instances.game_log(os.path.join(ml.DATA, "game_logs", "1"))
        os.makedirs(os.path.dirname(log), exist_ok=True)
        write(log, text.encode())
        ml._LAST_START.clear()
        ml._LAST_START.update(proc=Proc())
        try:
            ml._watch_loop([], want, {}, set(), 2, 3, TOP, clock.now, 900, 2.0, lambda: True, lambda: entries, lambda: 2)
        finally:
            ml.time, ml.DATA = real, data
            ml._LAST_START.clear()
            ml._LAST_START.update(last)
        return ml.LAUNCH["state"], ml.LAUNCH["msg"]
    bad = "[W] openhod: modules: data/player/dllc00000001.dll left out: its clone slot 0x82000000 is taken\n"
    state, msg = watch("[I] openhod: modules: 1 module\n", {"cave": "Cave"})
    check(state == "ok", "nothing left out: ok", (state, msg))
    state, msg = watch(bad, {"cave": "Cave"})
    check(state == "error" and "dllc00000001.dll" in msg and "1 character or enemy module" in msg, "one left out: said, with its name", (state, msg))
    state, msg = watch(bad, {"gone": "Gone"})
    check(state == "error" and "Gone (gone)" in msg and "dllc00000001.dll" in msg, "and beside a chapter that is missing", (state, msg))


def test_first_look():
    """the start check's first look: our game has ended, and another one of the same exe runs or not"""
    from hodlib import directplay
    real = directplay.api_route, directplay.running, ml.game_running, ml.packages, ml.marketplace, dict(ml._LAST_START)
    directplay.api_route, directplay.running = lambda exe: True, lambda: False
    ml.packages, ml.marketplace = lambda cfg: [], lambda cfg: TOP
    ml._LAST_START.clear()
    ml._LAST_START.update(proc=type("P", (), {"poll": lambda self: 0xC0000135})())
    try:
        for other, state, word in ((False, "error", "0xC0000135"), (True, "ok", "outside the Mod Loader")):
            ml.game_running = lambda other=other: other
            ml._watch_launch({"exe": os.path.join(TOP, "harmonyrecomp.exe"), "content_root": TOP}, [], limit=1, every=0.01)
            check(ml.LAUNCH.get("state") == state and word in (ml.LAUNCH.get("msg") or ""),
                  "another game running: %s -> %s" % (other, state), dict(ml.LAUNCH))
    finally:
        directplay.api_route, directplay.running, ml.game_running, ml.packages, ml.marketplace = real[:5]
        ml._LAST_START.clear()
        ml._LAST_START.update(real[5])


def main():
    real = {k: getattr(ml, k) for k in ("DATA", "WAIT_NOTE", "EDITOR_CHANGED", "AOT_CACHE", "SHARED_PARTS", "HODMODS", "game_running", "game_data_dir")}
    detect, docs = gamepaths.detect, gamepaths.documents_folder
    ml.game_running, ml.game_data_dir = lambda: False, lambda cfg: None
    gamepaths.detect = lambda *a, **k: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
    gamepaths.documents_folder = lambda: os.path.join(TOP, "Documents")   # (never the player's own)
    try:
        for t in (test_grab, test_skeletons, test_things, test_next_chapter, test_shapes, test_identity, test_watch_loop, test_left_out_modules, test_first_look, test_launch, test_instance, test_mod_json, test_headers, test_twins, test_thin_floors, test_left_off):
            run(t)
    finally:
        gamepaths.detect, gamepaths.documents_folder = detect, docs
        for k, v in real.items():
            setattr(ml, k, v)
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_start_faults: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    sys.stdout.flush()
    os._exit(1 if bad else 0)   # (a start check still waiting must not hold the run)


if __name__ == "__main__":
    main()
