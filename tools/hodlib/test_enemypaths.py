"""Enemy patrol paths outside the game (hodlib/enemypaths.py, tools/hodproxy/enemypaths.h, ENEMY_PATROL_PATHS.md): a
level's paths and placements become manifest data, the data is cleaned as the loader cleans it, the kind file's text
(and gate 2: no official stage), installed packages are read, a level's build carries them and needs Enhanced Level
Editor Features, a chapter carries them, the level check, kinds.write_files writes and removes the file, and the HoD
proxy's parser and integrate hook (test_enemypaths.cpp, built here with the portable clang) take the loader's text.
Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_enemypaths.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, enemypaths, hodmod, kinds  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


PATH = {"id": 1, "points": [[80, 200], [140, 200], [200, 200]], "mode": "pingpong", "speed": 60, "pause": 0.5}
SK = {"x": 200, "y": 200, "name": "ya_skl", "path": 1}

# ---------------------------------------------------------------- a level's data
p = {"normal": {"enemies": [SK, {"x": 4, "y": 4, "name": "ya_skl"}], "paths": [PATH, dict(PATH, id=2)]}}
d = enemypaths.project_data(p)
ok("placements with a path become links; Hard with no placements plays Normal's: one link for both difficulties",
   d and d["links"] == [{"x": 200, "y": 200, "name": "ya_skl", "path": 1}], d)
ok("only linked paths are kept, each with its layer", d and [(q["id"], q["layer"]) for q in d["paths"]] ==
   [(1, "normal"), (1, "hard")], d)
ok("a path's defaults: resume on", d and d["paths"][0]["resume"] is True and d["paths"][0]["mode"] == "pingpong")
ok("no linked placement: no data", enemypaths.project_data({"normal": {"enemies": [], "paths": [PATH]}}) is None and
   enemypaths.project_data(None) is None)
ok("a class a path can't move is left out (a boss, a zombie)",
   enemypaths.project_data({"normal": {"enemies": [dict(SK, name="zombi"), dict(SK, name="fafni")], "paths": [PATH]}}) is None)
ok("a path with one point is left out", enemypaths.project_data({"normal": {"enemies": [SK],
                                                                              "paths": [dict(PATH, points=[[1, 1]])]}}) is None)
c = enemypaths.clean_path(dict(PATH, speed=9999, pause=-3, mode="zigzag", points=[[1.4, 2.6], [3, 4], "x"]))
ok("clean_path clamps speed and pause, defaults the mode, rounds points", c == {
    "id": 1, "points": [[1, 3], [3, 4]], "mode": "pingpong", "speed": 480, "pause": 0.0, "resume": True}, c)
ok("bad data is None", enemypaths.clean_data("junk") is None and enemypaths.clean_data({"links": "x"}) is None)
ok("a link to a missing path is left out", enemypaths.clean_data(
    {"paths": [dict(PATH, layer="normal")], "links": [dict(SK, path=7, layer="normal")]}) is None)
ok("a link with no layer needs its path in both layers", enemypaths.clean_data(
    {"paths": [dict(PATH, layer="normal")], "links": [SK]}) is None and enemypaths.clean_data(
    {"paths": [dict(PATH, layer="normal"), dict(PATH, layer="hard")], "links": [SK]}) is not None)

# ---------------------------------------------------------------- Enemy Maker copies
CES = [{"id": "pskl", "base": "ya_skl"}, {"id": "pext", "base": "axe_am", "ai": {"mode": "extend"}},
       {"id": "owalk", "base": "axe_am", "ai": {"mode": "replace"}}, {"id": "pboss", "base": "ya_skl", "boss": True},
       {"id": "pcl", "base": "ya_skl", "clone": {"name": "x"}}, {"id": "pmod", "base": "mod:a/b"}]
ok("a copy of a class a path moves is the row <class>.* (data only, or an extend AI)",
   enemypaths.path_class("@pskl", CES)[:2] == ("ya_skl", "ya_skl.*") and enemypaths.path_class("@pext", CES)[1] == "axe_am.*")
ok("refused, each with a reason: a boss, a module clone, a copy not in the level",
   all(enemypaths.path_class(n, CES)[0] is None and enemypaths.path_class(n, CES)[2] for n in ("@pboss", "@pcl", "@gone")))
ok("a replace AI copy is the row <class>.* moved by its AI; a game mod's enemy the row * moved by its script",
   enemypaths.path_class("@owalk", CES)[:2] == ("axe_am", "axe_am.*") and enemypaths.path_by("@owalk", CES) == "ai" and
   enemypaths.path_class("@pmod", CES)[:2] == ("*", "*") and enemypaths.path_by("@pmod", CES) == "script" and
   enemypaths.path_by("@pskl", CES) == "hook" and enemypaths.path_by("@pext", CES) == "hook" and
   enemypaths.path_by("ya_skl") == "hook")
CES2 = CES + [{"id": "zai", "base": "zombi", "ai": {"mode": "replace", "level": "script", "script": "state a:\n    move path\n"}},
              {"id": "zdat", "base": "zombi"}, {"id": "fboss", "base": "fafni", "ai": {"mode": "replace"}}]
ok("a copy of any base-game enemy with an AI follows by its AI; data-only or a boss class: refused",
   enemypaths.path_class("@zai", CES2)[:2] == ("zombi", "zombi.*") and enemypaths.path_class("@zdat", CES2)[0] is None and
   enemypaths.path_class("@fboss", CES2)[0] is None)
pc = {"custom_enemies": CES2, "normal": {"enemies": [dict(SK, name="@pskl"), dict(SK, x=300, name="@owalk"),
                                                     dict(SK, x=400, name="@zai"), dict(SK, x=500, name="@pmod"),
                                                     dict(SK, x=600, name="@pcl")], "paths": [PATH]}}
dc = enemypaths.project_data(pc)
ok("a level's copies: the usable ones become links (<class>.*, * for a mod's enemy), the module clone not",
   dc and [k["name"] for k in dc["links"] if k.get("layer") in (None, "normal")] == ["ya_skl.*", "axe_am.*", "zombi.*", "*"], dc)
ok("clean_data keeps rows of known classes, base-game copies and *, never a boss class's copies",
   enemypaths.clean_data({"paths": [dict(PATH, layer="normal")], "links": [dict(SK, name="zombi.*", layer="normal")]}) and
   enemypaths.clean_data({"paths": [dict(PATH, layer="normal")], "links": [dict(SK, name="*", layer="normal")]}) and
   enemypaths.clean_data({"paths": [dict(PATH, layer="normal")], "links": [dict(SK, name="fafni.*", layer="normal")]}) is None and
   enemypaths.clean_data({"paths": [dict(PATH, layer="normal")], "links": [dict(SK, name="zombi", layer="normal")]}) is None)
pr = enemypaths.problems(pc)
ok("the level check: the AI copy without `move path` and the module clone (with its reason); not the AI that says it",
   len(pr) == 2 and "never says `move path`" in pr[0] and "@owalk" in pr[0] and "own module" in pr[1], pr)
ok("Glasya Labolas and the Succubus are walker classes", enemypaths.CLASSES.get("grasha") is False and
   enemypaths.CLASSES.get("sakyu") is False)
ok("the miniboss Minotaur and the flyers Imp and Witch are classes", enemypaths.CLASSES.get("minoHD") is False and
   enemypaths.CLASSES.get("imp") is True and enemypaths.CLASSES.get("majo") is True)

# ---------------------------------------------------------------- the kind file
ok("a Hard layer with no enemies: one row for both difficulties on Normal's path (no Hard copy)",
   enemypaths.text({"stage31_00": d}) == "kinds 1\npts stage31_00 1 1 60 30 1 80 200 140 200 200 200\n"
                                         "path stage31_00 200 200 ya_skl 1\n", enemypaths.text({"stage31_00": d}))
dh = enemypaths.project_data({"normal": p["normal"], "hard": {"enemies": [SK], "paths": [dict(PATH, speed=90)]}})
t = enemypaths.text({"stage31_00": dh})
want = ("kinds 1\npts stage31_00 1 1 60 30 1 80 200 140 200 200 200\npts stage31_00 5001 1 90 30 1 80 200 140 200 200 200\n"
        "path:n stage31_00 200 200 ya_skl 1\npath:h stage31_00 200 200 ya_skl 5001\n")
ok("the kind file's text (Hard's own path: ids + 5000, pause in frames)", t == want, t)
dl = enemypaths.clean_data({"paths": [dict(PATH, layer="normal"), dict(PATH, layer="hard")],
                            "links": [{"x": 200, "y": 200, "name": "ya_skl", "path": 1}]})
ok("a manifest link for both difficulties on equal paths: one row",
   enemypaths.text({"s1": dl}).count("\npath ") == 1 and enemypaths.text({"s1": dl}).count("\npts ") == 1)
ok("a Hard layer of its own with the same path and placement: shared too",
   enemypaths.text({"s1": enemypaths.project_data({"normal": p["normal"], "hard": {"enemies": [SK], "paths": [PATH]}})})
   == "kinds 1\npts s1 1 1 60 30 1 80 200 140 200 200 200\npath s1 200 200 ya_skl 1\n")


def lvl(npaths, per=1):
    """A level: npaths paths, each with per linked Skeletons; Hard plays Normal's."""
    return enemypaths.project_data({"normal": {
        "enemies": [dict(SK, x=10 * (i * per + j), path=i + 1) for i in range(npaths) for j in range(per)],
        "paths": [dict(PATH, id=i + 1) for i in range(npaths)]}})


ok("the caps are the proxy's (1024 paths, 4096 placements)", enemypaths.MAX_PATHS == 1024 and enemypaths.MAX_ROWS == 4096)
big = enemypaths.text({"stage31_00": lvl(100)})
ok("one level with 100 paths and an empty Hard layer: every path and placement written, once",
   big.count("\npts ") == 100 and big.count("\npath ") == 100 and "drop" not in big)
many = {"st%02d" % i: lvl(64) for i in range(17)}
dropped = []
tm = enemypaths.text(many, dropped=dropped)
ok("16 levels of 64 paths fit (1024), the 17th is left out whole and named; the file says so",
   tm.count("\npts ") == 1024 and dropped == ["st16"] and "\ndrop st16 64 64\n" in tm and " st16 " not in
   tm.replace("drop st16", ""), (tm.count("\npts "), dropped))
dropped = []
tf = enemypaths.text(many, first=["st16"], dropped=dropped)
ok("the editor's Play copy (first) goes in before the others", dropped == ["st15"] and "pts st16 " in tf, dropped)
dropped = []
tr = enemypaths.text({"a": lvl(2, 1500), "b": lvl(2, 600), "c": lvl(1, 1096)}, dropped=dropped)
ok("placements: 4096 in all; a level that doesn't fit is left out, a later smaller one still goes in",
   dropped == ["b"] and tr.count("\npath ") == 4096, (dropped, tr.count("\npath ")))
ok("the level check: more than 512 enemies on paths in one level", any(
    "512" in q for q in enemypaths.problems({"normal": {"enemies": [dict(SK, x=2 * i) for i in range(513)],
                                                         "paths": [PATH]}})) and not any(
    "512" in q for q in enemypaths.problems({"normal": {"enemies": [dict(SK, x=2 * i) for i in range(512)],
                                                         "paths": [PATH]}})))
ok("no data: no file", enemypaths.text({}) == "" and enemypaths.text({"stage31_00": None}) == "")
ok("gate 2: an official package's stage is never written", enemypaths.text({"stage31_00": d}, skip_stages={"stage31_00"}) == "")
ok("a bad stage name is left out", enemypaths.text({"bad name": d}) == "")

# ---------------------------------------------------------------- installed packages, write_files
tmp = tempfile.mkdtemp()
try:
    ed = os.path.join(tmp, "HoDEditor_31")
    os.makedirs(os.path.join(ed, "data", "stage"))
    json.dump(dict(p, stage="stage31_00"), open(os.path.join(ed, "editor_project.json"), "w"))
    from hodlib.stage import StageDef
    import inspect
    got = enemypaths.rows_from_content(tmp)
    ok("an editor install without a stage definition is skipped", got == {}, got)
    kinds.write_files(tmp, {"enemy_paths.txt": t, "boss_rules.txt": "kinds 1\n"})
    kp = os.path.join(tmp, "kinds", "enemy_paths.txt")
    ok("write_files writes the engine kinds' files (enemy_paths.txt, boss_rules.txt)",
       os.path.exists(kp) and open(kp).read() == t and os.path.exists(os.path.join(tmp, "kinds", "boss_rules.txt")))
    kinds.write_files(tmp, {})
    ok("and takes them away when a start has none", not os.path.exists(kp) and
       not os.path.exists(os.path.join(tmp, "kinds", "boss_rules.txt")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- level check, features, wiring
probs = enemypaths.problems({"normal": {"enemies": [dict(SK, name="zombi"), dict(SK, path=9),
                                                    dict(SK, y=600)], "paths": [PATH]}})
ok("the level check: a class a path can't move, a missing path, a walker's far points",
   len(probs) == 3 and "can't move" in probs[0] and "missing" in probs[1] and "x only" in probs[2], probs)
ok("enemy-paths is a hub feature and an engine kind", hodmod.FEATURES.get("enemy-paths") == hodmod.HUB_VAR and
   "enemy-paths" in hodmod.ENGINE_FEATURES)
src = {f: open(os.path.join(TOOLS, *f.split("/")), encoding="utf-8").read() for f in (
    "hodlib/build_package.py", "modloader/modloader.py", "editor/server.py", "hodproxy/features.h")}
ok("the build carries the data and needs Enhanced Level Editor Features",
   "enemypaths.project_data(project)" in src["hodlib/build_package.py"] and "or enemy_paths or" in src["hodlib/build_package.py"])
ok("the loader writes the kind file, never for an official stage (gate 2)",
   "enemypaths.text(path_data, first=path_first, dropped=ep_dropped)" in src["modloader/modloader.py"] and "if s not in official" in src["modloader/modloader.py"])
ok("the editor's chapter export carries it", '"enemy_paths": r["enemy_paths"]' in src["editor/server.py"])
ok("the proxy's hooks are installed only with rows (boot as when, gate 1)",
   src["hodproxy/features.h"].count("&enemypaths::boot}") == 2)
ok("the proxy's class list matches the tools'", all('{"%s", ' % n in open(
    os.path.join(TOOLS, "hodproxy", "enemypaths.h"), encoding="utf-8").read() for n in enemypaths.CLASSES))
# the AI's `move path` (phase 2): format 2, EXT path_move; refused on a DLC base; shown back as it was written
from hodlib import enemyai  # noqa: E402
_bc, _meta = enemyai.compile_script("state a:\n    if has_path:\n        move path 2\n    move path\n", base="zombi")
ok("`move path [SPEED]` compiles to format 2 with its lines noted", _meta["format"] == enemyai.FORMAT2 and
   _meta["path"] == [3, 4], _meta)
try:
    enemyai.check({"mode": "replace", "level": "script", "script": "state a:\n    move path\n"}, base="DLL_Bigbat")
    _why = ""
except enemyai.ScriptError as e:
    _why = str(e)
ok("`move path` on a DLC base is refused (its AI runs in its own module)", "own module" in _why, _why)
ok("`move path` on a base-game copy passes the AI check",
   enemyai.check({"mode": "replace", "level": "script", "script": "state a:\n    move path\n"}, base="zombi")[2])
ok("the rules' path move reads back as written", enemyai.action_text({"do": "move", "mode": "path", "speed": 0}) ==
   "move path" and enemyai.action_text({"do": "move", "mode": "path", "speed": 1.5}) == "move path 1.5")
_sim = enemyai.simulate(_bc, seconds=1.0)
ok("the preview stands on `move path` (no level, no path)", len(_sim) > 3 and len({round(f[1], 3) for f in _sim}) == 1,
   _sim[:3])
from hodlib import sharepack, version  # noqa: E402
ok("a level with linked paths: level format 10, share pack 8", sharepack._level_format(p) == 10 <= version.LEVEL_FORMAT
   and sharepack.pack_version_of(p) == 8 <= version.SHARE_PACK_VERSION)
ok("a level with paths but no linked enemy keeps its format", sharepack._level_format(
    {"normal": {"enemies": [], "paths": [PATH]}}) < 10)

# ---------------------------------------------------------------- the proxy's parser and integrate (C++ harness)
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
if os.path.exists(CLANG):
    bd = tempfile.mkdtemp()
    try:
        exe = os.path.join(bd, "t.exe")
        open(os.path.join(bd, "enemy_paths.txt"), "w", newline="\n").write(t)
        env = dict(os.environ)
        vs = os.path.join(TOOLS, "vsenv.cmd")
        cmd = 'call "%s" >nul && "%s" -O1 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" "%s" -o "%s"' % (
            vs, CLANG, os.path.join(TOOLS, "hodproxy"), os.path.join(TOOLS, "hodproxy", "test_enemypaths.cpp"), exe)
        bat = os.path.join(bd, "build.cmd")
        with open(bat, "w") as f:
            f.write("@echo off\n" + cmd + "\n")
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        ok("the harness builds", r.returncode == 0, (r.stdout + r.stderr)[-1500:])
        if r.returncode == 0:
            r = subprocess.run([exe], cwd=bd, capture_output=True, text=True, timeout=60)
            for ln in r.stdout.splitlines():
                if ln.startswith(("ok  ", "FAIL")):
                    ok("proxy: " + ln[5:], ln.startswith("ok"))
            ok("the harness ran to the end", r.returncode == 0 and "passed" in r.stdout, r.stdout[-800:])
    finally:
        shutil.rmtree(bd, ignore_errors=True)
else:
    print("(no portable clang: the proxy harness is skipped)")

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s %s%s" % ("ok  " if good else "FAIL", what, (": %s" % (detail,))[:600] if not good and detail != "" else ""))
print("%d of %d passed" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
