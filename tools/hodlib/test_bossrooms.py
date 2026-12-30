"""Boss rooms outside the game (hodlib/bossrooms.py, OPENHOD_MODDING_GAPS.md §4a): entries are cleaned, the kind file's
text matches what OpenHoD's parser takes (bossroom.cpp), the build writes them with game room ids, the chapter pack
carries them (format 15), an older pack has none, and the Mod Loader writes boss_rooms.txt only for a build that runs
them. Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_bossrooms.py"""
import base64
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "modloader"))
from hodlib import bossrooms, build_package, chapterpack, hodmod, kinds, roomids, sharepack, version  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)
import make_hodmods  # noqa: E402
from modloader import modloader as ml  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


D = {"x": 640, "y": 480, "name": "bossDoor"}
E = {"x": 1300, "y": 500, "name": "zombi"}
ROOM = {"room": 2, "end": "clear", "camera": True, "bar": True, "doors": [D], "bind": [E], "label": "The Keep"}

# ---------------------------------------------------------------- cleaning
c = bossrooms.clean_entries([ROOM])
ok("a whole entry stays", c == [ROOM], c)
ok("defaults: clear, camera and bar on", bossrooms.clean_entries([{"room": 3}]) ==
   [{"room": 3, "end": "clear", "camera": True, "bar": True, "doors": [], "bind": []}])
ok("bad entries are left out", bossrooms.clean_entries([{"room": 0}, {"room": True}, {"room": 2, "end": "win"},
   {"room": 2, "diff": "x"}, "junk", {"room": 70000}]) == [] and bossrooms.clean_entries("junk") == [])
two = bossrooms.clean_entries([{"room": 2, "diff": "n"}, {"room": 2, "diff": "h"}, {"room": 2, "diff": "n"},
                               {"room": 2}, {"room": 4}, {"room": 4, "diff": "h"}])
ok("one entry per room and difficulty", [(e["room"], e.get("diff")) for e in two] == [(2, "n"), (2, "h"), (4, None)], two)
m = bossrooms.clean_entries([{"room": 1, "doors": [{"x": 1, "y": 2, "name": "++shutterV"}, {"x": 1, "y": 2, "name": "shutterV"},
                              {"x": 1, "y": 2, "name": "eraseWall"}, {"x": -1, "y": 2, "name": "shutterH"}, {"x": 1.5, "y": 2, "name": "bossDoor"}],
                              "bind": [{"x": 5, "y": 6, "name": "@mine"}, {"x": 5, "y": 7, "name": "has space"}]}])[0]
ok("doors: '+' stripped, each once, no eraseWall, x as u16", m["doors"] == [{"x": 1, "y": 2, "name": "shutterV"},
   {"x": 65535, "y": 2, "name": "shutterH"}], m["doors"])
ok("a made-from-scratch enemy binds by position", m["bind"] == [{"x": 5, "y": 6, "name": "*"}], m["bind"])
long_label = bossrooms.clean_label("é" * 80 + "\n")
ok("a label is at most 63 bytes, one line", len(long_label.encode("utf-8")) <= 63 and "\n" not in long_label, long_label)

# ---------------------------------------------------------------- the kind file
t = bossrooms.text({"stage31_99": [ROOM, dict(ROOM, room=4, diff="h", end="chest", camera=False, bar=False, doors=[], bind=[], label="key_boss")]})
ok("the kind file's text", t == "kinds 1\nroom stage31_99 2 clear cam,bar\ndoor stage31_99 2 640 480 bossDoor\n"
   "bind stage31_99 2 1300 500 zombi\nlabel stage31_99 2 \"The Keep\"\nroom:h stage31_99 4 chest -\n"
   "label stage31_99 4 key_boss\n", t)
ok("no rooms: no file", bossrooms.text({}) == "" and bossrooms.text({"s": []}) == "")
ok("a door shared by Normal and Hard entries is written once",
   bossrooms.text({"s": [dict(ROOM, diff="n"), dict(ROOM, diff="h")]}).count("door s 2 ") == 1)
ok("a room past 255 is not written (game ids only)", bossrooms.text({"s": [dict(ROOM, room=300)]}) == "")
many = [dict(ROOM, room=r, doors=[], bind=[]) for r in range(1, 256)]
gone = {}
ok("at most 256 room rows, the rest counted by stage", bossrooms.text({"a": many, "b": many}, dropped=gone).count("\nroom ") == 256
   and gone == {"b": {"rooms": 254}}, gone)
ok("what is left out, in words", bossrooms.left_out({"b": {"rooms": 254, "doors": 1}}, {"b": "Castle"}) == "Castle: 254 rooms, 1 door")
ok("300 boss rooms of a level are kept", len(bossrooms.clean_entries([dict(ROOM, room=r) for r in range(1, 301)])) == 300)
gone = {}
bossrooms.text({"a": [dict(ROOM, doors=[{"x": i, "y": 0, "name": "shutterV"} for i in range(600)], bind=[])]}, dropped=gone)
ok("doors past 512 are counted", gone == {"a": {"doors": 88}}, gone)
from hodlib import toolcaps   # noqa: E402
toolcaps.tool_exe = lambda: None   # (this PC's own game does not matter here)
FREE, gone = dict(toolcaps.FORK, **toolcaps.TABLES), {}
ok("level-tables: every room and door is written", bossrooms.text(
    {"a": many, "b": many, "c": [dict(ROOM, doors=[{"x": i, "y": 0, "name": "shutterV"} for i in range(600)])]},
    dropped=gone, caps=FREE).count("\nroom ") == 511 and not gone, gone)
notes = build_package.table_notes("s", [{"kind": "need", "x": i, "y": 0, "name": "a"} for i in range(300)], many, 300)
ok("the build names what the game leaves out", len(notes) == 2 and "last 44 do nothing" in notes[0] and
   "45 of the level's 300 boss rooms" in notes[1], notes)
ok("the build says nothing for a level that fits", build_package.table_notes("s", [], many, 255) == [])
ok("game ids: the mapping is applied and unmapped rooms drop", [e["room"] for e in bossrooms.game_entries(
   [dict(ROOM, room=300), dict(ROOM, room=301)], {300: 7})] == [7])
ok("no mapping: the room numbers as they are", bossrooms.game_entries([ROOM], {})[0]["room"] == 2)
ok("the engine file list has it", bossrooms.FILE in kinds.ENGINE_FILES)
ok("the loader's feature is known and never asks the proxy for it", hodmod.FEATURES.get(bossrooms.HUB_ID) == hodmod.HUB_VAR
   and bossrooms.HUB_ID in hodmod.ENGINE_FEATURES)

# ---------------------------------------------------------------- the view held in Survival
HELD = dict(ROOM, survival_camera=True)
ok("the word stays only when it is true, and a level without it is as it was", bossrooms.clean_entries([HELD]) == [HELD] and
   bossrooms.clean_entries([dict(ROOM, survival_camera=v) for v in (1,)]) == [ROOM] and bossrooms.clean_entries([dict(ROOM, survival_camera=False)]) == [ROOM])
plain = bossrooms.text({"s": [ROOM]}, hold=True)
ok("a hold row, for its difficulty, only for a game that knows it", bossrooms.text({"s": [HELD]}, hold=True) == plain + "hold s 2\n" and
   bossrooms.text({"s": [HELD]}) == plain == bossrooms.text({"s": [ROOM]}) and
   bossrooms.text({"s": [dict(HELD, diff="n"), dict(ROOM, diff="h")]}, hold=True).count("hold:n s 2\n") == 1 and
   "hold:h" not in bossrooms.text({"s": [dict(HELD, diff="n"), dict(ROOM, diff="h")]}, hold=True))
ok("it goes along into the game's room numbers", bossrooms.game_entries([dict(HELD, room=300)], {300: 7})[0].get("survival_camera") is True)

# ---------------------------------------------------------------- level format, room ids
p = {"boss_rooms": [ROOM]}
ok("a level with boss rooms is format 15, share pack 13", sharepack._level_format(p) == 15 and
   sharepack.pack_version_of(p) == 13 <= version.SHARE_PACK_VERSION and version.LEVEL_FORMAT >= 15)
import numpy as np  # noqa: E402
spec = roomids.special_rooms({"boss_rooms": [dict(ROOM, room=300)]}, np.zeros((4, 4), np.uint32))
ok("a boss room keeps a game id of its own", 300 in spec, spec)

# ---------------------------------------------------------------- a level's build and its chapter
scratch = tempfile.mkdtemp(prefix="bossrooms_")
try:
    base = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    base.update(package=31, chapter=31, stage="stage31_99", name="zz_bossrooms_test", id="zzbossrooms")
    r0 = build_package.build(copy.deepcopy(base), install=False, out_dir=os.path.join(scratch, "a"))
    ok("none: no rows, no need", "boss_rooms" not in r0, r0.get("boss_rooms"))
    lvl = dict(copy.deepcopy(base), boss_rooms=[ROOM])
    r = build_package.build(lvl, install=False, out_dir=os.path.join(scratch, "b"))
    ok("a level with boss rooms: the package carries them and needs Enhanced Level Editor Features",
       r.get("boss_rooms") == [ROOM] and "collision-shapes" in r.get("needs_hodmods"), (r.get("boss_rooms"), r.get("needs_hodmods")))
    saved = json.load(open(os.path.join(r["path"], "editor_project.json"), encoding="utf-8"))
    ok("the saved project keeps them", saved.get("boss_rooms") == [ROOM] and "boss_rooms_game" not in saved)
    # room numbers past 255: the build renumbers them, and the install says which game ids the boss rooms got, also none
    far = copy.deepcopy(base)
    cells = np.frombuffer(base64.b64decode(far.pop("hit")), np.uint8).reshape(-1, 2).astype(np.uint32)
    cells = (cells[:, 1] + 300) << 8 | cells[:, 0]
    far.update(hit32=base64.b64encode(cells.astype("<u4").tobytes()).decode(), boss_room=0, boss_rooms_more=[])
    inside = int(cells[0] >> 8)
    for what, room, want in (("with cells", inside, 1), ("without cells", 2, 0)):
        rf = build_package.build(dict(copy.deepcopy(far), boss_rooms=[dict(ROOM, room=room)]), install=False,
                                 out_dir=os.path.join(scratch, "far%d" % want))
        sf = json.load(open(os.path.join(rf["path"], "editor_project.json"), encoding="utf-8"))
        got = sf.get("boss_rooms_game")
        ok("renumbered rooms, a boss room %s: the install's game ids" % what, isinstance(got, list) and len(got) == want and
           all(1 <= e["room"] <= 255 for e in got) and sf["boss_rooms"][0]["room"] == room, got)
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzbossrooms", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "boss_rooms": r["boss_rooms"],
           "made_with": version.made_with(version.EDITOR, level_format=15)}
    pk = os.path.join(scratch, "t" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    info = chapterpack.read_manifest(pk)
    ok("its .hodchapter carries the rows, format 15, needs the mod", info["boss_rooms"] == [ROOM] and
       info.get("format") == chapterpack.FORMAT_BOSS_ROOMS and "collision-shapes" in info["needs_hodmods"],
       (info.get("boss_rooms"), info.get("format"), info.get("needs_hodmods")))
    chapterpack.export_package(r["path"], hdr, pk, dict(man, boss_rooms="junk", needs_hodmods=[]))
    info = chapterpack.read_manifest(pk)
    ok("junk rows are none, no format 15", info["boss_rooms"] == [] and info.get("format") != chapterpack.FORMAT_BOSS_ROOMS, info.get("format"))
finally:
    shutil.rmtree(scratch, ignore_errors=True)

# ---------------------------------------------------------------- the Mod Loader's kinds plan
elef = make_hodmods.BUILTIN_UUIDS["collision-shapes"][""]
plan0 = {"mods": [("collision-shapes", elef, "Enhanced Level Editor Features", kinds.legacy_block())], "feats": {"kinds": "HOD_KINDS"},
         "notes": []}
pkg = {"kind": "mod", "name": "HoDMod_34", "title": "Boss room level", "stages": [{"stage": "stage34_00"}],
       "mod": {"needs_hodmods": ["collision-shapes"], "boss_rooms": [ROOM]}}
ml.game_data_dir = lambda cfg: ""
on = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [pkg], lambda f: True)
ok("a build that runs them: boss_rooms.txt and the feature", on["texts"].get("boss_rooms.txt", "").startswith(
   "kinds 1\nroom stage34_00 2 clear cam,bar\n") and on["feats"].get("boss-rooms") == "HOD_FEATURES", on["texts"])
held = dict(pkg, mod=dict(pkg["mod"], boss_rooms=[HELD]))
for f, want in (("survival-camera", True), ("", False)):
    t = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [held], lambda q, f=f: q == f or q != "survival-camera")["texts"]["boss_rooms.txt"]
    ok("the Mod Loader writes the hold row: %s" % want, ("hold stage34_00 2\n" in t) == want, t)
off = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [pkg], lambda f: f != "boss-rooms")
ok("any other game: no file, a note says the doors stay shut", "boss_rooms.txt" not in off["texts"] and
   "boss-rooms" not in off["feats"] and any("stay shut" in n for n in off["notes"]), off.get("notes"))
ed = {"kind": "editor", "name": "HoDEditor_33", "title": "Editor", "stages": [{"stage": "stage33_00"}],
      "mod": {"needs_hodmods": ["collision-shapes"], "boss_rooms": [dict(ROOM, room=300)],
              "boss_rooms_game": [dict(ROOM, room=5)]}}
eo = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [ed], lambda f: True)
ok("an editor install with renumbered rooms: its game ids", "room stage33_00 5 " in eo["texts"].get("boss_rooms.txt", ""),
   eo["texts"].get("boss_rooms.txt"))
ed["mod"].update(boss_rooms=[ROOM], boss_rooms_game=[])
eo = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [ed], lambda f: True)
ok("an editor install whose boss rooms have no game id: no file, never the editor's numbers",
   "boss_rooms.txt" not in eo["texts"] and "boss-rooms" not in eo["feats"], eo["texts"].get("boss_rooms.txt"))
del ed["mod"]["boss_rooms_game"]
eo = ml._kinds_tables({"exe": None}, copy.deepcopy(plan0), [ed], lambda f: True)
ok("an editor install with its own numbers (255 rooms or fewer): those", "room stage33_00 2 " in
   eo["texts"].get("boss_rooms.txt", ""), eo["texts"].get("boss_rooms.txt"))

tmp = tempfile.mkdtemp(prefix="bossrooms_kind_")
try:
    text = bossrooms.text({"s": [dict(ROOM, label="Ch\u00e2teau \u57ce")]})
    kinds.write_files(tmp, {bossrooms.FILE: text})
    with open(os.path.join(tmp, "kinds", bossrooms.FILE), encoding="utf-8") as f:
        got = f.read()
    ok("a non-ASCII label is written as UTF-8", got == text and "Ch\u00e2teau \u57ce" in got, got)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

bad = [o for o in out if not o[1]]
for what, _c, detail in bad:
    print("FAIL: %s %s" % (what, detail))
print("test_bossrooms: %d/%d passed" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
