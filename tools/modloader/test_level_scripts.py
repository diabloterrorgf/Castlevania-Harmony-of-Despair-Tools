"""Offline test of OpenHoD level scripts, the tools side (docs/research/OPENHOD_LEVEL_SCRIPTS.md section 1): the project's
level_script (formats), a level's build and export carrying script.lua and the manifest's "script" (chapter format 14),
the installed chapter folder keeping it, and the Mod Loader's OpenHoD start writing a behaviour mod per chapter with a
script (none on a proxy start, none for a chapter without one, the 64-mod and 2047-character caps). Temporary folders
only; no game is started.

  py -3 -I tools/modloader/test_level_scripts.py
"""
import json
import os
import shutil
import sys
import tempfile
import types
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import build_package, chapterpack, levelscript, sharepack, version  # noqa: E402
from hodlib import gamelinks  # noqa: E402

gamelinks.carry_all()   # (nothing linked: the pack's format then says what this test is about; links: test_gamelinks.py)
from modloader import hodmods, modloader as ml  # noqa: E402

FAILS = []
LEVEL = "0123456789ab4def8123456789abcdef"            # (32 hex)
LEVEL_DASHED = "01234567-89ab-4def-8123-456789abcdef"
SCRIPT = "function on_stage_start()\n  log('hi')\nend\n"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    return False


def main():
    tmp = tempfile.mkdtemp(prefix="levelscript_")
    try:
        part_a()
        part_b(tmp)
        part_c(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


# ---------------------------------------------------------------- the helpers and the formats
def part_a():
    check(levelscript.project_script({"level_script": SCRIPT}) == SCRIPT, "project_script: the text")
    check(levelscript.project_script({}) == "" and levelscript.project_script({"level_script": "  \n"}) == ""
          and levelscript.project_script({"level_script": 5}) == "", "project_script: absent, blank or not text: none")
    check(raises(lambda: levelscript.project_script({"level_script": "x" * (levelscript.MAX_BYTES + 1)}),
                 levelscript.LevelScriptError), "project_script: over 1 MB refused")
    check(len(levelscript.project_script({"level_script": "x" * levelscript.MAX_BYTES})) == levelscript.MAX_BYTES,
          "project_script: exactly 1 MB taken")
    check(levelscript.mod_id(LEVEL_DASHED) == "level-0123456789ab4def" and levelscript.mod_id(LEVEL.upper()) ==
          "level-0123456789ab4def", "mod_id: level- + the first 16 hex digits, lower case")
    check(levelscript.behaviour_text(1, 41, LEVEL_DASHED.upper()) == "api 1\nlua main\nchapter 41\nuuid %s\n" % LEVEL,
          "behaviour_text: api / lua main / chapter / uuid (32 lower hex)")
    check(levelscript.manifest_script({"script": {"lua": "script.lua"}}) == {"lua": "script.lua"}
          and levelscript.manifest_script({"script": {"lua": "../x.lua"}}) is None
          and levelscript.manifest_script({}) is None, "manifest_script: only script.lua")
    check(sharepack._level_format({"format": 9, "level_script": SCRIPT}) == 14 <= version.LEVEL_FORMAT
          and sharepack.pack_version_of({"level_script": SCRIPT}) == 12 <= version.SHARE_PACK_VERSION,
          "a level with a script: level format 14, share pack 12")
    check(sharepack._level_format({"format": 9, "level_script": "  "}) == 9 and sharepack.pack_version_of({}) == 1,
          "a level without one (or a blank one): as before")
    check(chapterpack.FORMAT_LEVEL_SCRIPT == 14 and 14 in chapterpack.FORMATS, "chapter format 14 is known")


# ---------------------------------------------------------------- build, export, read, install
def part_b(tmp):
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_99", name="zz_lvlscript_test", id="zzlvlscript")
    r0 = build_package.build(lvl, install=False, out_dir=os.path.join(tmp, "a"))
    check("level_script" not in r0, "a build without a script: no level_script in its result")
    r = build_package.build(dict(lvl, level_script=SCRIPT), install=False, out_dir=os.path.join(tmp, "b"))
    check(r.get("level_script") == SCRIPT, "a build with a script passes it through")
    check(raises(lambda: build_package.build(dict(lvl, level_script="x" * (levelscript.MAX_BYTES + 1)), install=False,
                 out_dir=os.path.join(tmp, "c")), levelscript.LevelScriptError), "a build refuses a script over 1 MB")

    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzlvlscript", "music_packs": [],
           "uuid": LEVEL_DASHED, "needs_hodmods": r["needs_hodmods"],
           "made_with": version.made_with(version.EDITOR, level_format=14)}
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    lua = os.path.join(tmp, "script.lua")
    with open(lua, "wb") as f:
        f.write(SCRIPT.encode("utf-8"))
    pk = os.path.join(tmp, "with" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, dict(man, script={"lua": "script.lua"}),
                               extra_files={"script.lua": lua})
    with zipfile.ZipFile(pk) as z:
        zm = json.loads(z.read("manifest.json"))
        check("script.lua" in z.namelist() and z.read("script.lua") == SCRIPT.encode("utf-8"), "the pack holds script.lua")
    check(zm.get("script") == {"lua": "script.lua"} and zm["format"] == chapterpack.FORMAT_LEVEL_SCRIPT,
          "its manifest says script and is format 14")
    info = chapterpack.read_manifest(pk)
    check(info["script"] == {"lua": "script.lua"}, "read_manifest exposes the script")

    pk0 = os.path.join(tmp, "without" + chapterpack.EXT)
    chapterpack.export_package(r0["path"], os.path.join(r0["path"], r0["content_id"] + ".header"), pk0, dict(man))
    i0 = chapterpack.read_manifest(pk0)
    with zipfile.ZipFile(pk0) as z:
        z0 = json.loads(z.read("manifest.json"))
    check(i0["script"] is None and "script" not in z0 and z0["format"] < chapterpack.FORMAT_LEVEL_SCRIPT,
          "a pack without a script: none, and not format 14")
    pk1 = os.path.join(tmp, "nofile" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk1, dict(man, script={"lua": "script.lua"}))
    check(chapterpack.read_manifest(pk1)["script"] is None, "a script field without its file is no script")
    pk2 = os.path.join(tmp, "badfield" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk2, dict(man, script={"lua": "../evil.lua"}), extra_files={"script.lua": lua})
    check(chapterpack.read_manifest(pk2)["script"] is None, "a script field naming another file is no script")

    content, headers = os.path.join(tmp, "content"), os.path.join(tmp, "headers")
    inst = chapterpack.install(pk, content, headers, 40, 41)
    sp = os.path.join(inst["folder"], "script.lua")
    check(os.path.isfile(sp) and open(sp, "rb").read() == SCRIPT.encode("utf-8"), "the installed chapter folder keeps script.lua")
    mj = json.load(open(os.path.join(inst["folder"], "mod.json"), encoding="utf-8"))
    check(mj.get("script") == {"lua": "script.lua"} and mj["installed_chapter"] == 41 and mj["uuid"] == LEVEL_DASHED,
          "its mod.json names the script, the chapter number and the uuid")
    inst0 = chapterpack.install(pk0, content, headers, 41, 42)
    check(not os.path.exists(os.path.join(inst0["folder"], "script.lua")), "a chapter without a script: no script.lua")

    # the editor's export (server.export_chapter): the project field becomes script.lua + the manifest field
    try:
        import server
    except Exception as e:  # noqa: BLE001
        check(False, "the editor server imports (%s)" % e)
        return
    projects = os.path.join(tmp, "projects")
    os.makedirs(projects)
    real = {k: getattr(sharepack, k) for k in ("PROJECTS",)}
    sharepack.PROJECTS = projects
    try:
        for name, extra in (("zz_lvlscript_test", {"level_script": SCRIPT}), ("zz_lvlscript_none", {})):
            proj = dict(lvl, name=name, id="zz" + name[-4:], **extra)
            with open(os.path.join(projects, name + ".json"), "w", encoding="utf-8") as f:
                json.dump(proj, f)
            out = server.export_chapter(proj, os.path.join(tmp, "exports"))
            m = chapterpack.read_manifest(out)
            with zipfile.ZipFile(out) as z:
                has = "script.lua" in z.namelist()
                body = z.read("script.lua") if has else b""
            if extra:
                check(has and body == SCRIPT.encode("utf-8") and m["script"] == {"lua": "script.lua"},
                      "export_chapter: script.lua in the .hodchapter and the manifest field")
            else:
                check(not has and m["script"] is None, "export_chapter: a level without a script exports none")
    finally:
        for k, v in real.items():
            setattr(sharepack, k, v)


# ---------------------------------------------------------------- the Mod Loader's start
def part_c(tmp):
    feat = os.path.join(tmp, "features")
    real_h, real_f, real_has = ml.HODMODS, hodmods.Mods.fork_runs_behaviour, hodmods.Mods.fork_has
    hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name == ml.LEVEL_SCRIPTS_FEATURE)
    ml.HODMODS = types.SimpleNamespace(feature_root=lambda: (os.makedirs(feat, exist_ok=True), feat)[1])
    log = []

    def chapter(n, uuid, script, key="installed_chapter"):
        d = os.path.join(tmp, "pk%d" % n)
        os.makedirs(d, exist_ok=True)
        if script is not None:
            with open(os.path.join(d, "script.lua"), "wb") as f:
                f.write(script.encode("utf-8"))
        return {"kind": "mod", "package": n, "folder": d, "stages": [{"chapter": n}],
                "mod": {"uuid": uuid, "title": "Level %d" % n, key: n}}

    u1, u2 = LEVEL_DASHED, "ffffffff-89ab-4def-8123-456789abcdef"
    pkgs = [chapter(41, u1, SCRIPT), chapter(42, u2, None),
            {"kind": "editor", "package": 99, "folder": os.path.join(tmp, "pk41"), "stages": [], "mod": {"uuid": u1}}]
    try:
        hodmods.Mods.fork_runs_behaviour = classmethod(lambda cls, cfg: True)
        v = ml.start_level_scripts({}, pkgs, "some-mod,other-mod", log.append)
        d = os.path.join(feat, "behaviour", "level-0123456789ab4def")
        check(v == "some-mod,other-mod,level-0123456789ab4def" and not log, "a fork start: its id goes after the mods' (%s)" % v)
        txt = open(os.path.join(d, "behaviour.txt"), "rb").read().decode("ascii")
        print(txt.replace("\n", " | "))
        check(txt == "api 1\nlua main\nchapter 41\nuuid %s\n" % LEVEL, "behaviour.txt: api, lua main, chapter 41, uuid")
        check(open(os.path.join(d, "main.lua"), "rb").read() == SCRIPT.encode("utf-8"), "main.lua is the chapter's script.lua")
        check(sorted(os.listdir(d)) == ["behaviour.txt", "main.lua"], "the folder holds those two files only")
        check(not os.path.exists(os.path.join(feat, "behaviour", "level-ffffffff89ab4def")),
              "a chapter without a script writes none (and Play's copy of the level is no chapter)")
        # the chapter number is this start's: a chapter installed again at another number
        pkgs2 = [chapter(41, u1, SCRIPT)]
        pkgs2[0]["mod"]["installed_chapter"] = 57
        ml.start_level_scripts({}, pkgs2, "", log.append)
        check("chapter 57\n" in open(os.path.join(d, "behaviour.txt"), encoding="ascii").read(),
              "the chapter line follows this start's number (57)")
        # the Level Editor's own installs run their script too (editor_project.json's level_script); Play's copy,
        # carrying the real level's uuid, gets its own id so the level's install keeps its script
        def editor(n, proj):
            d = os.path.join(tmp, "ed%d" % n)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "editor_project.json"), "w", encoding="utf-8") as f:
                json.dump(proj, f)
            return {"kind": "editor", "package": n, "folder": d, "stages": [{"chapter": n}], "mod": None}
        play = editor(32, {"id": "__playtest__", "uuid": u1, "level_script": "-- play copy\n"})
        own = editor(45, {"id": "lvl", "uuid": u2, "level_script": "-- own install\n"})
        blank = editor(46, {"id": "lvl3", "uuid": "bbbbbbbb-89ab-4def-8123-456789abcdef", "level_script": "  "})
        log.clear()
        v = ml.start_level_scripts({}, [chapter(41, u1, SCRIPT), own, blank, play], "", log.append)
        from hodlib import identity as _idn
        pid = levelscript.mod_id(_idn._v5(_idn.parse(u1), ["play-copy"], "Play copy"))
        ids = v.split(",")
        check(ids[0] == pid and sorted(ids[1:]) == ["level-0123456789ab4def", "level-ffffffff89ab4def"] and not log,
              "editor installs run their script; Play's copy has its own id (%s)" % v)
        pd = os.path.join(feat, "behaviour", pid)
        check(open(os.path.join(pd, "main.lua"), "rb").read() == b"-- play copy\n" and
              "chapter 32\n" in open(os.path.join(pd, "behaviour.txt"), encoding="ascii").read(),
              "Play's copy runs at chapter 32")
        check(open(os.path.join(d, "main.lua"), "rb").read() == SCRIPT.encode("utf-8") and
              "chapter 41\n" in open(os.path.join(d, "behaviour.txt"), encoding="ascii").read(),
              "the level's own install keeps its script at chapter 41")
        check(not os.path.exists(os.path.join(feat, "behaviour", "level-bbbbbbbb89ab4def")), "a blank script writes none")
        # a stale level mod of an earlier start goes; a game mod's own folder stays
        stale = os.path.join(feat, "behaviour", "level-deadbeefdeadbeef")
        keep = os.path.join(feat, "behaviour", "some-mod")
        os.makedirs(stale)
        os.makedirs(keep)
        ml.start_level_scripts({}, pkgs, "some-mod", log.append)
        check(not os.path.exists(stale) and os.path.isdir(keep), "a stale level mod folder goes, a game mod's stays")
        # the caps
        many = ",".join("m%d" % i for i in range(63))   # 63 mods: room for one level script
        pkgs3 = [chapter(41, u1, SCRIPT), chapter(43, "aaaaaaaa-89ab-4def-8123-456789abcdef", SCRIPT)]
        log.clear()
        v = ml.start_level_scripts({}, pkgs3, many, log.append)
        ids = v.split(",")
        check(len(ids) == 64 and ids[-1] == "level-0123456789ab4def", "64 mods: the first level script fits, the next does not")
        check(len(log) == 1 and "level-aaaaaaaa89ab4def" in log[0] and "Level 43" in log[0], "the one left out is logged: %s" % log)
        check(not os.path.exists(os.path.join(feat, "behaviour", "level-aaaaaaaa89ab4def")), "the one left out is not written")
        long_ids = ",".join("x" * 39 for _ in range(51))   # 51 * 40 - 1 = 2039 characters: 23 more would pass 2047
        log.clear()
        v = ml.start_level_scripts({}, pkgs3[:1], long_ids, log.append)
        check(v == long_ids and len(log) == 1, "2047 characters: the level script is left out and logged")
        # run-time spawns: --@spawn lines become spawn lines on a build with "spawn-enemy", else are left out and logged
        spawn_script = ("--@spawn zombi\n  --@spawn  DLL_FCzombi \r\n--@spawn zombi\n--@spawn has space x\n"
                        "--@spawn 01234567-89ab-4def-8123-456789abcdef\nlocal t = hod.spawn_enemy('zombi', 64, 64)\n")
        check(levelscript.spawn_kinds(spawn_script) ==
              (["zombi", "DLL_FCzombi", "01234567-89ab-4def-8123-456789abcdef"], []),
              "spawn_kinds: in order, once each, a line with more words is no directive")
        check(levelscript.spawn_kinds("--@spawn %s\n" % ("x" * 16))[1] == ["x" * 16], "a 16-letter name is a bad word")
        check(levelscript.behaviour_text(1, 41, LEVEL, ["zombi"]) ==
              "api 1\nlua main\nchapter 41\nuuid %s\nspawn zombi\n" % LEVEL, "behaviour_text: spawn lines last")
        pkgs4 = [chapter(41, u1, spawn_script + "--@spawn " + "y" * 20 + "\n")]
        shutil.rmtree(os.path.join(feat, "behaviour"), ignore_errors=True)
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name in (ml.LEVEL_SCRIPTS_FEATURE, "spawn-enemy"))
        log.clear()
        ml.start_level_scripts({}, pkgs4, "", log.append)
        txt = open(os.path.join(d, "behaviour.txt"), encoding="ascii").read()
        check(txt.endswith("spawn zombi\nspawn DLL_FCzombi\nspawn 01234567-89ab-4def-8123-456789abcdef\n") and
              len(log) == 1 and "y" * 20 in log[0], "a spawn-enemy build: the spawn lines; the bad word logged (%s)" % log)
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name == ml.LEVEL_SCRIPTS_FEATURE)
        log.clear()
        ml.start_level_scripts({}, pkgs4, "", log.append)
        txt = open(os.path.join(d, "behaviour.txt"), encoding="ascii").read()
        check("spawn" not in txt and any("no run-time spawns" in x for x in log),
              "a build without spawn-enemy: no spawn line, logged")
        # items and characters as values: --@api 2 on a build with "script-values", else left out; no line is api 1
        check([levelscript.script_api(x) for x in (b"x = 1", b"-- a\n  --@api 2 \r\n", b"--@api 1", b"--@api 3", b"--@api two",
                                                      b"--@api 2 -- values\n")] ==
              [1, 2, 1, None, None, 2], "script_api: the line's number, 1 without it; a note may follow it")
        pkgs5 = [chapter(41, u1, "--@api 2\n" + SCRIPT)]
        log.clear()
        v = ml.start_level_scripts({}, pkgs5, "a-mod", log.append)
        check(v == "a-mod" and not os.path.exists(d) and len(log) == 1 and "api 2" in log[0],
              "a build without script-values: an api 2 level script is left out and logged (%s)" % log)
        check(ml._start_levels({}, pkgs5) == [] and len(ml._start_levels({}, pkgs3[1:])) == 1,
              "the script limit doesn't count a level script that is left out anyway")
        full = []
        log.clear()
        v = ml.start_level_scripts({}, pkgs5 + pkgs3[1:], ",".join("m%d" % i for i in range(64)), log.append, full.append)
        check(len(v.split(",")) == 64 and len(log) == 1 and "api 2" in log[0] and len(full) == 1 and "Level 43" in full[0],
              "its own line writer for a script past the limit (%s, %s)" % (log, full))
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name in (ml.LEVEL_SCRIPTS_FEATURE, "script-values"))
        log.clear()
        ml.start_level_scripts({}, pkgs5, "", log.append)
        check(open(os.path.join(d, "behaviour.txt"), encoding="ascii").read().startswith("api 2\nlua main\n") and not log,
              "a build with it: api 2")
        check(len(ml._start_levels({}, pkgs5)) == 1, "and the script limit counts it")
        ml.start_level_scripts({}, [chapter(41, u1, SCRIPT)], "", log.append)
        check(open(os.path.join(d, "behaviour.txt"), encoding="ascii").read().startswith("api 1\n"), "a script without the line: api 1")
        # an OpenHoD build whose stamp lacks "level-scripts" (it would refuse the chapter line): none
        shutil.rmtree(os.path.join(feat, "behaviour"), ignore_errors=True)
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: False)
        v = ml.start_level_scripts({}, pkgs, "some-mod", log.append)
        check(v == "some-mod" and not os.path.exists(os.path.join(feat, "behaviour")),
              "an OpenHoD build without the level-scripts feature: no level mod")
        hodmods.Mods.fork_has = classmethod(lambda cls, cfg, name: name == ml.LEVEL_SCRIPTS_FEATURE)
        # a proxy start (or an OpenHoD build without the behaviour engine): none
        shutil.rmtree(os.path.join(feat, "behaviour"), ignore_errors=True)
        hodmods.Mods.fork_runs_behaviour = classmethod(lambda cls, cfg: False)
        log.clear()
        v = ml.start_level_scripts({}, pkgs, "some-mod", log.append)
        check(v == "some-mod" and not os.path.exists(os.path.join(feat, "behaviour")) and not log,
              "a proxy start: no level mod, the value unchanged")
    finally:
        ml.HODMODS = real_h
        hodmods.Mods.fork_runs_behaviour = real_f
        hodmods.Mods.fork_has = real_has


if __name__ == "__main__":
    sys.exit(main())
