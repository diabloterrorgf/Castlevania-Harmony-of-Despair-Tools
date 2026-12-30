"""Enemies made from scratch as data and script (hodlib/scriptenemies.py): from the library into a level, a chapter and a share
pack, and out of the file alone on a PC that has nothing else; no code in any file; hostile files are refused in plain words.
No game, DLC or compiler is needed.

  .venv/Scripts/python.exe -I tools/hodlib/test_scriptenemies.py"""
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import time
import wave
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, customenemies as ce, enemylib, enemyproxy, forkids, levelmodules as lm, scriptenemies as se, sharepack, toolcaps  # noqa: E402
from hodlib.scratch import ownedit, ownkind, selftest_m5  # noqa: E402
from hodlib.stage import Enemy, SetFile, StageDef  # noqa: E402
from hodlib.test_no_shared_dlls import files_of, has_xex, programs, zipped  # noqa: E402

FAILS = []
EID = "zspit"
NAME = enemylib.clone_name(EID)
LUA = """-- the Spitter
local spitter = hod.enemy("spitter")
spitter.first = "wait_for_you"

function spitter.states.wait_for_you(me)
  me:play("%s")
  if me:has_player() then return "fire" end
end

function spitter.states.fire(me)
  me:face("player")
  me:shoot("spit")
  me:sound("squeal")
  me:wait(1.5)
  return "wait_for_you"
end
"""
FALL, DEATH = "enemy-shot-fall", "enemy-death-anim"
FEATURES = {se.FEATURE, FALL, DEATH, enemyproxy.FORK_RUNS_FEATURE}


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else " (%s)" % (str(detail)[:600],)))
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, *errors):
    try:
        got = fn()
    except (errors or (ce.CustomEnemyError, chapterpack.PackError, ValueError)) as ex:
        check(part in str(ex), what, ex)
        return
    check(False, what, "not refused: %r" % (got,))


def library_enemy(assets, falls=True, **more):
    """falls: one of its shots falls and has a strength of its own (only for a game that lists FALL)."""
    own, _ = selftest_m5._shooter(assets, name=NAME, stem=EID)
    for k in se.BUILD_ONLY:
        own.pop(k, None)
    own["boss"] = True
    own["shots"][0]["sound"] = "squeal"
    if falls:
        own["shots"][1].update(gravity=360, power=0.5)
    own["sound_on"] = {"death": "squeal"}
    anims = se_anims(own)
    with wave.open(os.path.join(assets, "squeal.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050), w.writeframes(b"\1\0" * 4000)
    e = {"id": EID, "version": 0, "kind": "own", "base": "own", "name": "Spitter", "desc": "It spits.", "bestiary": True, "hp": 40, "attack": 14,
         "defense": 0, "defense2": 0, "points": 200, "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0,
         "resist": [0] * 11, "own": own, "sounds": [{"name": "squeal", "file": "squeal.wav"}],
         "ai": {"mode": "replace", "level": "lua", "lua": LUA % anims[0]}}
    return enemylib.save(dict(e, **more))


def se_anims(own):
    from hodlib import enemylua
    return enemylua.anim_names([a["name"] for a in own["anims"]])


def package(tmp, recipe, shared=True):
    """A built package (31) of a level with one enemy of the recipe, as build_package leaves it."""
    dst = tempfile.mkdtemp(dir=tmp)
    st = os.path.join(dst, "data", "stage")
    os.makedirs(st), os.makedirs(os.path.join(dst, "000info"))
    for n in ("map31_00.dds", "stage31_00_hit.hit2"):
        open(os.path.join(st, n), "wb").close()
    open(os.path.join(dst, "000info", "package31.dat"), "wb").close()
    with open(os.path.join(st, "stage31_def.dat"), "wb") as f:
        f.write(StageDef("stage31_00", "map31_00", 7, chapterpack.text_bank(31) | 0x0C << 16, 0, 0, 0, 0, "BGM_1_1", "").serialize())
    with open(os.path.join(st, "stage31_00_set.dat"), "wb") as f:
        f.write(set_file([ce.PLACEHOLDER % k for k in range(len(recipe["enemies"]))]))
    notes = []
    ce.write_recipe(dst, recipe, assets_dir=enemylib.ASSETS, shared=shared, notes=notes)
    return dst, notes


def set_file(names):
    return SetFile(players=[(10, 10)], enemies=[Enemy(5 + k, 5, n) for k, n in enumerate(names)]).serialize()


def pack(tmp, dst, **man):
    hdr = os.path.join(tmp, "h.header")
    with open(hdr, "wb") as f:
        f.write(bytes(chapterpack.HEADER_SIZE))
    out = os.path.join(tmp, "p%d.hodchapter" % len(os.listdir(tmp)))
    return chapterpack.export_package(dst, hdr, out, dict({"title": "T", "package": 31, "stage": "stage31_00", "map": "map31_00",
                                                          "uuid": "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3d2e"}, **man))


def level(e, eid="a"):
    entry, _ = enemylib.to_level(e)
    return {"name": "zz_script", "id": "x", "uuid": "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3d2e", "width": 16, "height": 16, "tilesets": [],
            "custom_enemies": [dict(entry, id=eid)], "normal": {"enemies": [{"name": "@" + eid, "x": 1, "y": 1, "flags": 0}]}}


def travels(tmp, content):
    print("---- from the library through a chapter")
    e = library_enemy(enemylib.ASSETS)
    check("ai_error" not in e, "the library takes its Lua", e.get("ai_error"))
    lv = level(e)
    check(se.names_of(lv) == [] and se.names_of(se.complete(lv)) == ["Spitter"] and se.names_of(lv) == [], "a level gets the whole enemy from the library, on a copy")
    lv = se.complete(lv)
    check(lm.share_refusal(level(e)) == "" and lm.of_project(lv) == [], "it can be shared, and needs no build", lm.share_refusal(level(e)))
    check(not set(se.BUILD_ONLY) & set(lv["custom_enemies"][0]["own"]["def"]["own"]), "what only a build needs stays here")
    _, recipe = ce.placeholders(lv)
    dst, _ = package(tmp, recipe)
    p = pack(tmp, dst)
    data = open(p, "rb").read()
    names = list(files_of(data))
    base = "package/data/enemy/own/%s/" % NAME.lower()
    check(not has_xex(data) and not any(n.lower().endswith(lm.PROGRAM_EXTS) for n in names), "no code in the file", names)
    check(sorted(n for n in names if n.startswith(base))[0] == base + "source/000.png" and not any("own.json" in n or n.endswith(".opd") for n in names),
          "its pictures and its text only", [n for n in names if n.startswith(base)])
    m = chapterpack.read_manifest(p)
    check(m["format"] == chapterpack.FORMAT_SCRIPT_ENEMIES and m["script_enemies"] == ["Spitter"] and m["enemy_modules"] == {} and not m["needs_dlc"], "what the Mod Loader reads", m)
    check(ce.pack_lacking_modules(p, "hodfork") == [], "nothing to build")

    # another PC: no library, no assets, no builds
    lib, ass = enemylib.LIB, enemylib.ASSETS
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "nolib"), os.path.join(tmp, "noassets")
    try:
        r = chapterpack.install(p, content, os.path.join(tmp, "headers"), 20, 12)
    finally:
        enemylib.LIB, enemylib.ASSETS = lib, ass
    f = r["folder"]
    got = se.read_file(f)
    inst = ce._installed_enemies(f)
    check(len(got) == 1 and len(inst) == 1 and got[0]["record"] == inst[0]["game_name"] and se.runs_script(inst[0]) and "runs" not in inst[0], "installed from the file alone", (got, inst))
    g = got[0]
    sprite = os.path.join(f, *g["sprite"].split("/"))
    check(g["id"] == "spitter" and g["uuid"] == e["uuid"] and os.path.isfile(sprite) and re.fullmatch(r"data/enemy/%s/p_[0-9a-z]{8}\.opd" % NAME, g["sprite"]), "its entry and pictures", g)
    check(open(os.path.join(f, *g["script"]["file"].split("/")), encoding="utf-8").read() == e["ai"]["lua"], "its script, letter for letter")
    check(g["boss"] is True and [s["name"] for s in g["shots"]] == ["spit", "rock"] and g["shots"][0]["sound"] == "squeal" and g["sounds"]["death"] == "squeal", "boss, shot and sounds", g)
    check("gravity" not in g["shots"][0] and (g["shots"][1]["gravity"], g["shots"][1]["power"]) == (360, 0.5), "a shot that falls, half as strong", g["shots"])
    check(all(os.path.isfile(os.path.join(f, "data", "sound", "%s_ENEMY_%s%s" % (a, g["sounds"]["bank"], x))) for a in ("VX", "VXJ") for x in (".xsb", ".xwb")), "its sound bank")
    rec = ce.read_records(os.path.join(f, "data", "enemy", "EnemyParam20.dat"))
    sf = SetFile.parse(open(os.path.join(f, "data", "stage", "stage20_00_set.dat"), "rb").read())
    check([ce.record_name(x) for x in rec] == [g["record"]] and [x.name for x in sf.enemies] == [g["record"]], "its record, and the level's placement names it")
    check(os.listdir(os.path.join(f, "data", "enemy", "dictionary")), "its Compendium picture")
    check(not programs(f) and not os.path.exists(os.path.join(f, "dll")) and not os.path.exists(os.path.join(f, "hodmods")), "no code in the install", programs(f))
    d = forkids.derive(f)
    check([x["record"] for x in d["enemies"]] == [g["record"]], "its identity for the game", d)

    print("---- from an install into a file again")
    out = os.path.join(tmp, "again.hodchapter")
    chapterpack.export_package(f, os.path.join(tmp, "headers", "HoDMod_20.header"), out, {"title": "T", "package": 20, "stage": "stage20_00", "map": "map20_00"})
    n2 = files_of(open(out, "rb").read())
    check("package/openhod_enemies.json" not in n2 and not any(n.endswith((".opd", "ai.lua")) or "ENEMY_" in n for n in n2), "what an install makes is not carried", list(n2))
    r2 = chapterpack.install(out, content, os.path.join(tmp, "headers"), 21, 13)
    g2 = se.read_file(r2["folder"])[0]
    check(g2["uuid"] == g["uuid"] and os.path.basename(g2["sprite"]) == os.path.basename(g["sprite"]) and g2["record"] == ce._installed_enemies(r2["folder"])[0]["game_name"],
          "installed again beside it: the same enemy, the same files", (g, g2))
    from modloader import modlist
    h = modlist.game_hash(f)
    with open(os.path.join(f, "openhod_enemies.json"), "a") as x:
        x.write(" ")
    check(modlist.game_hash(f) == h, "what an install makes is in no set code")
    check(lm.of_folder(f) == [], "a mod list may hold its file")
    return p, lv


def loader(content):
    print("---- the start check")
    real = enemyproxy.runtime_of, enemyproxy.fork_has_feature
    enemyproxy.runtime_of = lambda exe: (exe, "hodfork")
    try:
        for have, bad in ((FEATURES, False), (FEATURES - {se.FEATURE}, True), (FEATURES - {FALL}, True)):
            enemyproxy.fork_has_feature = lambda exe, name, have=have: name in have
            r = enemyproxy.plan("x.exe", content)
            check(bool(r["unusable"]) == bad and bool([p for p in r["problems"] if "Spitter" in p]) == bad, "a game that %s them: %s" % (("lacks", "said") if bad else ("runs", "starts")), r["problems"])
    finally:
        enemyproxy.runtime_of, enemyproxy.fork_has_feature = real


def hostile(tmp, content, p):
    print("---- hostile files")
    good = files_of(open(p, "rb").read())
    rec = "package/" + ce.RECIPE

    def with_def(change, files=None):
        r = json.loads(good[rec])
        change(r["enemies"][0])
        q = os.path.join(tmp, "h%d.hodchapter" % len(os.listdir(tmp)))
        with open(q, "wb") as f:
            f.write(zipped(dict(good, **dict({rec: json.dumps(r)}, **(files or {})))))
        return chapterpack.install(q, content, os.path.join(tmp, "headers"), 22, 14)

    def lua(text):
        return lambda e: e["own"]["def"].update(lua=text)
    before = sorted(os.listdir(content))
    refused(lambda: with_def(lua("\x1bLuaT\0\x19\x93")), "is not a text", "compiled Lua")
    refused(lambda: with_def(lua("local e = hod.enemy('x'\n")), "its script has a mistake (line", "Lua that can't be read")
    refused(lambda: with_def(lua("x" * 300000)), "too long", "an endless script")
    refused(lambda: with_def(lua(5)), "script is damaged", "a script that is a number")
    refused(lambda: with_def(lua('local e = hod.enemy("../x")\nfunction e.states.a(me) end')), "small letters", "a script's name that is a path")
    refused(lambda: with_def(lambda e: e["own"].update({"def": 5})), lm.NOT_SHARED[:40], "a description that is a number")
    refused(lambda: with_def(lambda e: e["own"]["def"].update(v=99)), "newer tools", "one of newer tools")
    refused(lambda: with_def(lambda e: e["own"]["def"]["own"].update(images=["../../x.png"])), "picture name", "a picture that is a path")
    refused(lambda: with_def(lambda e: e["own"]["def"]["own"].update(images=["C:/Windows/x.png"] * 9)), "picture name", "a picture on a drive")
    refused(lambda: with_def(lambda e: e["own"]["def"]["own"]["images"].__setitem__(0, "nope.png")), "is missing in the file", "a picture that isn't there")
    refused(lambda: with_def(lambda e: e["own"]["def"]["own"].update(name="DLL_Other")), "another enemy's", "another enemy's description")
    refused(lambda: with_def(lambda e: e["own"]["def"]["own"]["frames"][0].update(boxes=[[0, 0, 1e308, 1]])), "whole number", "endless numbers")
    pic = "package/data/enemy/own/%s/source/000.png" % NAME.lower()
    refused(lambda: with_def(lambda e: None, {pic: b"not a picture"}), "cannot be read", "a picture that is none")
    refused(lambda: with_def(lambda e: None, {pic: b"MZ" + bytes(58) + b"\x80\0\0\0" + bytes(64) + b"PE\0\0"}), "a program where none belongs", "a program as a picture")
    refused(lambda: with_def(lambda e: None, {"package/openhod_enemies.json": b"{}"}), "made on install, not carried", "a list of enemies of its own")
    refused(lambda: with_def(lambda e: e["own"].pop("def")), lm.NOT_SHARED[:40], "one without its description: as an old file")
    check(sorted(os.listdir(content)) == before, "none of them left anything", os.listdir(content))
    real = toolcaps.has_feature
    toolcaps.has_feature = lambda name, exe=None: name != se.FEATURE and real(name, exe)
    try:
        refused(lambda: with_def(lambda e: None), "needs a newer OpenHoD", "a game that can't run them")
        toolcaps.has_feature = lambda name, exe=None: name != FALL and real(name, exe)
        refused(lambda: with_def(lambda e: None), "a projectile that falls", "a game whose shots can't fall")
    finally:
        toolcaps.has_feature = real


def forms(tmp):
    print("---- every kind of behaviour")
    e = enemylib.load(EID)
    base = copy.deepcopy(e)
    idle = dict(base, own=dict(base["own"], move=dict(base["own"]["move"], think="idle")))
    check("lua" not in se.describe(idle), "stands still: no script")
    for ledges in ("turn", "walk off"):
        for chance in (0, 3):
            pt = dict(speed=40, ledges=ledges, pause_chance=chance, pauses=[0.5, 1.25], idle=0, walk=1, cooldown=0.2)
            d = se.describe(dict(base, own=dict(base["own"], move=dict(base["own"]["move"], think="patrol", patrol=pt))))
            check(("pause" in d["lua"]) == bool(chance) and ("ledges\n" in d["lua"]), "its patrol (%s, %d) as Lua, without a mistake" % (ledges, chance), d["lua"])
    old = dict(base, ai={"mode": "replace", "level": "script", "script": selftest_m5.SHOOT_SCRIPT})
    d = se.describe(old)
    check('me:shoot("spit"' in d["lua"], "an AI in the old language goes as Lua", d["lua"])
    refused(lambda: se.describe(dict(base, ai=None)), "has no AI", "my AI without one")
    refused(lambda: se.describe(dict(base, ai=dict(base["ai"], lua=base["ai"]["lua"].replace('"fire"', '"fier"')))), "its script has a mistake (line", "a state that doesn't exist")
    refused(lambda: se.describe(dict(base, own=dict(base["own"], frames=[], anims=[], shots=[]))), "no frames", "a draft")

    refused(lambda: se.describe(dict(base, ai=dict(base["ai"], lua="\x1bLua"))), "is not a text", "compiled Lua in the library")
    one, two = ({"own": {"name": NAME, "def": se.describe(base)}, "sounds": [{"name": "squeal", "file": f}]} for f in ("squeal.wav", "other.wav"))
    with open(os.path.join(enemylib.ASSETS, "other.wav"), "wb") as f:
        f.write(open(os.path.join(enemylib.ASSETS, "squeal.wav"), "rb").read()[:-2] + b"\7\7")
    check(se.content_tag(one, enemylib.ASSETS, enemylib.ASSETS) != se.content_tag(two, enemylib.ASSETS, enemylib.ASSETS), "another sound under one name: files of their own")

    print("---- what a level says when it can't be shared")
    lv = level(e)
    lv["custom_enemies"][0]["library"]["version"] = 77
    check("Update from library" in lm.share_refusal(lv), "changed since", lm.share_refusal(lv))
    lv["custom_enemies"][0]["library"] = {"id": "zzzzz", "version": 1}
    check("not in your enemy library" in lm.share_refusal(lv), "gone from the library", lm.share_refusal(lv))


def script_only(tmp, content):
    print("---- a script only the new way can say")
    from editor import enemymaker as M
    lua = """local e = hod.enemy("spitter")
local steps = {1, 2, 3}

function e.states.go(me)
  me:say("step " .. steps[math.random(3)])
  me:hide()
  me:wait(1)
end
"""
    base = enemylib.load(EID)
    ai = {"mode": "replace", "level": "lua", "lua": lua}
    req = {"id": "spitter", "lua": lua, "base": "own", "mode": "replace", "own": {"own": base["own"]}, "seconds": 1, "sounds": ["squeal"]}
    e = enemylib.validate(dict(base, ai=ai))
    check("ai_error" not in e and e.get("ai_script_only") is True and e["ai"]["lua"] == lua, "no draft: the game runs its script", e.get("ai_error"))
    entry, _ = enemylib.to_level(e)
    check("ai" not in entry and se.describe(e)["lua"] == lua, "a level has it in its description, not as an AI the old way refuses", entry.get("ai"))
    r = M.ai_script(req)
    check(r["game"] == {"ok": True}, "the Enemy Maker: the game can run it", r.get("game"))
    check(M.own_ready(e) == "", "and it can be tried in the game", M.own_ready(e))
    bad = enemylib.validate(dict(base, ai=dict(ai, lua=lua.replace("me:hide", "me:hied"))))
    check("ai_error" in bad and "ai_script_only" not in bad, "with a mistake it is a draft", bad.get("ai_error"))
    real = toolcaps.has_feature
    toolcaps.has_feature = lambda name, exe=None: name != se.FEATURE and name in FEATURES
    try:
        old, r = enemylib.validate(e), M.ai_script(req)
        check("can't run this line yet" in old.get("ai_error", "") and "ai_script_only" not in old and not r["game"]["ok"] and r["game"]["line"] == 2,
              "a game without them: a draft, and the line is named", (old.get("ai_error"), r.get("game")))
    finally:
        toolcaps.has_feature = real
    own = base["own"]
    b = copy.deepcopy(own)
    b["frames"][0]["boxes"] = [[-5, -10, 5, -10]]
    refused(lambda: se.describe(dict(base, own=b)), "has no size", "a first box without height")
    refused(lambda: se.describe(dict(base, own=dict(own, sound_on={"death": 40000}))), "no game sound 40000", "a sound number the game doesn't have")


def death_anims(tmp):
    print("---- what it shows when it dies")
    from hodlib.scratch import ownedit, scriptkind
    e = enemylib.load(EID)
    own = dict(copy.deepcopy(e["own"]), shots=[dict(e["own"]["shots"][0], sound=None)])
    own.pop("boss")
    k = len(own["anims"]) - 1
    without = ownedit.validate(own)
    check("death_anim" not in without and without == ownedit.validate(dict(own, death_anim=None)), "without one: nothing of it is written", without)
    v = ownedit.validate(dict(own, death_anim=k))
    check(v["death_anim"] == k and v["anims"][k]["loop"] is False and v["v"] == ownedit.V_FALL, "kept, it never loops, and older tools refuse it", v)
    want = copy.deepcopy(without)
    want["anims"][k]["loop"] = False
    check(v == dict(want, death_anim=k, v=ownedit.V_FALL) and ownedit.validate(v) == v, "nothing else changes", v)
    for bad, part in (({"death_anim": 0}, "its first animation"), ({"death_anim": k + 1}, "none of its"), ({"death_anim": -1}, "none of its"), ({"death_anim": True}, "none of its"),
                      ({"death_anim": 1.0}, "none of its"), ({"death_anim": "die"}, "none of its"),
                      ({"death_anim": own["shots"][0]["anim"]}, "a projectile is drawn with")):
        refused(lambda bad=bad: ownedit.validate(dict(own, **bad)), part, "refused: %r" % (bad,), ownedit.OwnEditError)
    for part in ("idle", "walk"):
        pt = dict(own["move"], think="patrol", patrol=dict({"speed": 40, "idle": 0, "walk": 1}, **{part: k}))
        refused(lambda: ownedit.validate(dict(own, shots=[], move=pt, death_anim=k)), "its patrol plays", "refused: the patrol's %s" % part, ownedit.OwnEditError)
        check(ownedit.validate(dict(own, shots=[], move=dict(pt, think="idle"), death_anim=k))["death_anim"] == k, "a patrol that is not on doesn't count")
    b = ownedit.validate(dict(own, death_anim=k, boss=True))
    g = scriptkind.entry(b, "u", "x", None, "p", packed=type("P", (), {"frames": [type("F", (), {"hitboxes": None})] * 99}), sounds=("squeal",))
    check(b["death_anim"] == k and ownedit.validate(b) == b and not ownedit.shows_death(b) and "death_anim" not in g and g["boss"] is True, "a boss keeps it, and the game doesn't get it", (b, g))
    check(ownedit.shows_death(ownedit.validate({x: y for x, y in b.items() if x != "boss"})), "no boss any more: it is shown")
    refused(lambda: ownedit.prepare(dict(own, shots=[], death_anim=k)), "only a newer OpenHoD", "the old way, that builds it", ownedit.OwnEditError)

    from editor import enemymaker as M
    from hodlib.scratch import ownstart
    for gone, want in (((), k), ((1,), k - 1), ((k,), None), (tuple(range(k)), None)):   # (animations whose frames are gone)
        o = dict(copy.deepcopy(v), shots=[])
        for i in gone:
            o["anims"][i]["keys"] = [[9999, 1]]
        ownstart._clamp_anims(o)
        check(o.get("death_anim") == want and len(o["anims"]) == k + 1 - len(gone), "Start from: animations %s go, its death is %s" % (gone, want), o.get("death_anim"))
    from hodlib.scratch import ownrom
    real = ownrom.table, ownrom.table_enemy, ownrom.enemy_rom, M._rom_body_boxes, ownrom.fill_from_table
    ownrom.table, ownrom.table_enemy = (lambda t: {"label": "a game"}), (lambda t, i: {"id": "e", "frames": [{"src": "a", "frame": 0}], "anims": [{"name": "a", "keys": [[0, 5]]}] * 2})
    ownrom.enemy_rom, M._rom_body_boxes, ownrom.fill_from_table = (lambda t, te: None), (lambda *a: (False, set())), (lambda o: None)
    clean, seen = ownedit.validate, []
    ownedit.validate = lambda o, label="it": seen.append(o) or (clean(o, label) if len(seen) == 1 else o)
    try:
        r = M.own_rom_use({"table": "t", "id": "e", "enemy": {"name": "S", "own": dict(own, death_anim=k)}})
        check(seen[0].get("death_anim") == k and "death_anim" not in r["own"] and len(r["own"]["anims"]) == 2, "From a ROM: none of the new animations is its death", r["own"].get("death_anim"))
    finally:
        ownedit.validate = clean
        ownrom.table, ownrom.table_enemy, ownrom.enemy_rom, M._rom_body_boxes, ownrom.fill_from_table = real

    old = enemylib.load(EID)
    enemylib.save(dict(old, own=dict(own, death_anim=k)))
    try:
        e = enemylib.load(EID)
        lv = se.complete(level(e))
        check(lv["custom_enemies"][0]["own"]["def"]["own"]["death_anim"] == k, "a level's copy has it")
        _, recipe = ce.placeholders(lv)
        for shared in (True, False):
            p = pack(tmp, package(tmp, recipe, shared)[0])
            content = tempfile.mkdtemp(dir=tmp)
            f = chapterpack.install(p, content, os.path.join(tmp, "headers"), 23, 15)["folder"]
            g, inst = se.read_file(f)[0], ce._installed_enemies(f)[0]
            check(g["death_anim"] == g["anims"][k]["name"] and g["anims"][k]["loop"] is False and "boss" not in g and "object" not in g, "what the game reads names the animation", g)
            check(inst["needs"] == [DEATH], "the install says what it needs", inst)
            check("hangs" not in g, "one that walks starts on the floor as ever", g)
        flier = json.loads(json.dumps(lv))
        d = flier["custom_enemies"][0]["own"]["def"]
        d["lua"] = "local FLIES = true\n" + d["lua"]
        f = chapterpack.install(pack(tmp, package(tmp, ce.placeholders(flier)[1], False)[0]), tempfile.mkdtemp(dir=tmp), os.path.join(tmp, "headers"), 23, 15)["folder"]
        g2 = se.read_file(f)[0]
        check(g2.get("hangs") is True and {k_: v for k_, v in g2.items() if k_ not in ("hangs", "uuid", "record", "sprite", "script", "sounds")} ==
              {k_: v for k_, v in g.items() if k_ not in ("uuid", "record", "sprite", "script", "sounds")}, "one whose script floats from its first frame on hangs in the air, else nothing changes", g2)
        # a level that older tools installed: the next start of the game brings it up to date, once, and nothing else of it changes
        path, top = os.path.join(f, "openhod_enemies.json"), os.path.dirname(f)
        with open(path, "rb") as x:
            new = x.read()
        doc = json.loads(new)
        del doc["enemies"][0]["hangs"]
        with open(path, "w", encoding="utf-8", newline="\n") as x:
            x.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        check(se.refresh_hangs(top) == [f] and se.read_file(f)[0] == g2, "a level installed before: its flier hangs after the next start, no install needed", se.read_file(f)[0])
        with open(path, "rb") as x:
            check(x.read() == new, "... and its file is the one an install writes today, byte for byte")
        check(se.refresh_hangs(top) == [] and se.refresh_hangs(os.path.join(tmp, "nowhere")) == [], "... once")
        lua = os.path.join(f, *se.read_file(f)[0]["script"]["file"].split("/"))
        with open(lua, "rb") as x:
            code = x.read()
        with open(lua, "wb") as x:
            x.write(b"local FLIES = true\n" + code)
        with open(path, "w", encoding="utf-8", newline="\n") as x:
            x.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        rec = os.path.join(f, *ce.RECIPE.split("/"))
        with open(rec, "rb") as x:
            whole = x.read()
        r2 = json.loads(whole)
        for e2 in r2["enemies"]:
            e2["base"] = "mod:somebody/flier"
        with open(rec, "w", encoding="utf-8") as x:
            json.dump(r2, x)
        check(se.refresh_hangs(top) == [], "an imported one that the level doesn't name (from a game mod) stays as it is")
        with open(rec, "wb") as x:
            x.write(whole)
        with open(lua, "wb") as x:
            x.write(code)
        with open(path, "wb") as x:
            x.write(b"{")
        check(se.refresh_hangs(top) == [], "a damaged one is left alone")
        o = {"move": {"gravity": True}, "rom": {"table": "ooe", "enemy": "gargoyle"}}
        mine = "local e = hod.enemy('x')\nfunction e.states.a(me) me:gravity(false) end"
        check(not se.hangs(o, "local FLIES = true") and se.hangs(dict(o, rom={"table": "ooe", "enemy": "bat"}), "local FLIES = true") and se.hangs(o, mine) and
              not se.hangs(dict(o, move={"gravity": False}), mine) and not se.hangs(o, None), "an imported statue stands, though its script floats; with the player's own script it goes by that")
        real = toolcaps.has_feature
        toolcaps.has_feature = lambda name, exe=None: name != DEATH and real(name, exe)
        try:
            refused(lambda: chapterpack.install(p, content, os.path.join(tmp, "headers"), 24, 16), "has a death animation: it needs a newer OpenHoD", "a game that can't show it: said at the install")
            toolcaps.has_feature = lambda name, exe=None: False
            refused(lambda: package(tmp, recipe, False), "has a death animation: it needs a newer OpenHoD", "a game without script enemies")
        finally:
            toolcaps.has_feature = real
        was = enemyproxy.runtime_of, enemyproxy.fork_has_feature
        enemyproxy.runtime_of = lambda exe: (exe, "hodfork")
        try:
            for have, lacks in ((FEATURES, False), (FEATURES - {DEATH}, True)):
                enemyproxy.fork_has_feature = lambda exe, name, have=have: name in have
                r = enemyproxy.plan("x.exe", content)
                check(bool(r["unusable"]) == lacks and bool([x for x in r["problems"] if "newest OpenHoD" in x]) == lacks, "the start check: a game that %s it" % ("lacks" if lacks else "has"), r["problems"])
        finally:
            enemyproxy.runtime_of, enemyproxy.fork_has_feature = was
    finally:
        enemylib.save(dict(old, version=enemylib.load(EID)["version"]))


def shot_ends(tmp):
    print("---- shots that live as long as their animation")
    A = lambda name, *keys: {"name": name, "keys": [list(k) for k in keys], "loop": False}   # noqa: E731
    S = lambda anim, ticks: {"anim": anim, "life": round(ticks / 60, 3)}   # noqa: E731
    own = {"frames": [{"boxes": [[0, 0, 8, 8]]}, {"boxes": []}, {}],
           "anims": [A("stand", (0, 4), (1, 4)), A("ink", (0, 30), (1, 30)), A("spin", (0, 4), (1, 4)), A("bone", (0, 30), (0, 30)), A("late", (1, 30), (0, 30)),
                     A("short", (0, 30), (1, 30)), A("both", (0, 30), (1, 30)), A("own", (0, 30), (2, 30)), A("said", (0, 30), (1, 30)), A("part", (0, 30), (1, 30)),
                     A("flame", (0, 40), (1, 41)), A("fall", (0, 30), (1, 30)), A("Big Bang", (0, 30), (1, 30)), A("arm", (0, 30), (1, 30))],
           "shots": [S(0, 8), S(1, 60), S(2, 40), S(3, 60), S(4, 60), S(5, 40), S(6, 60), S(6, 200), S(7, 60), S(8, 60), S(9, 60), S(10, 84), S(11, 60), S(12, 60), S(13, 60)],
           "parts": [{"name": "p", "anim": 9}], "death_anim": 11}
    for s, name in zip(own["shots"], ("stand", "ink", "spin", "bone", "late", "short", "both", "both 2", "own", "said", "part", "flame", "fall", "bang", "arm")):
        s["name"] = name
    was = copy.deepcopy(own)
    script = 'me:play("said") me:shoot("ink") if me:animation_done() then me:shoot("flame") end local HIT = {"big_bang", 3} me:part_play("p", 1, "arm")'
    new = se.shot_ends_held(own, script)
    changed = {a["name"]: b["keys"] for a, b in zip(own["anims"], new["anims"]) if a != b}
    check(changed == {"ink": [[0, 30], [1, 36]], "flame": [[0, 40], [1, 50]]} and own == was and {k: v for k, v in new.items() if k != "anims"} == {k: v for k, v in was.items() if k != "anims"},
          "the last picture is held, of those alone that end with their animation and without a box", changed)
    check(se.shot_ends_held(new, script) is new, "once")
    body = {way: se.shot_ends_held(own, way % "ink")["anims"][1] == own["anims"][1] for way in ('me:play("%s")', "me:play '%s'", 'me:attack("%s")', 'me:part_play("p", 2, "%s")', 'local LOOK = {anim = "%s"}')}
    check(all(body.values()), "what its body shows stays, however the script says it, also with a shot of that name", body)
    check(se.shot_ends_held(dict(own, parts=[{"name": "p", "anim": 9, "turned": 2}]), script)["anims"][10] == own["anims"][10], "so does each of a part's turned pictures")

    def hurts_late(keys, life, fps, first):
        """Whether its last frames show the first picture again. The game: a loop goes back by its length less a tick (823D3330)."""
        ticks, t, pic = sum(n for _, n in keys), first / fps, 0
        for f in range(1, 2000):
            at, k = int(t * 60 + 1e-6), 0
            while k < len(keys) - 1 and at >= sum(n for _, n in keys[:k + 1]):
                k += 1
            if pic == 1 and k == 0:
                return True
            pic = k
            t += 1 / fps
            if t >= (ticks - 1) / 60:
                t -= (ticks - 1) / 60
            if f / fps >= life - 1e-4:
                return False
    ink = own["shots"][1]["life"]
    check(all(hurts_late(own["anims"][1]["keys"], ink, fps, 1) and not hurts_late(changed["ink"], ink, fps, k) for fps in (30, 45, 60) for k in (0, 1)), "it doesn't start over any more, at 30, 45 and 60 frames a second")

    e = library_enemy(enemylib.ASSETS)
    lv = se.complete(level(e))
    d = lv["custom_enemies"][0]["own"]["def"]["own"]
    s = d["shots"][0]
    k = next(i for i in range(1, len(d["anims"])) if i == s["anim"])
    clear = len(d["frames"])
    d["frames"].append(dict(copy.deepcopy(d["frames"][d["anims"][k]["keys"][0][0]]), boxes=[], name="clear"))
    d["anims"][k]["keys"] = [[d["anims"][k]["keys"][0][0], 20], [clear, 10]]
    for x in d["shots"]:
        x["life"] = 0.5 if x["anim"] == k else x["life"]
    _, recipe = ce.placeholders(lv)
    dst, _ = package(tmp, recipe)
    ce.finalize(dst, 31, tempfile.mkdtemp(dir=tmp))
    from hodlib.sprites import Opd
    entry = se.read_file(dst)[0]
    got = [tuple(q)[:2] for q in Opd(os.path.join(dst, *entry["sprite"].split("/"))).anims[k].keys]
    check(got == [(d["anims"][k]["keys"][0][0], 20), (clear, 16)] and entry["shots"][0]["life"] == 0.5, "an install writes it so, its life as it was", (got, entry["shots"][0]))


def thin_floors(tmp):
    print("---- placed over a platform whose upper half alone catches")
    from hodlib.stage import Hit2, Spawner, x_word, y_px, y_word
    want = {-5: 12, 0: 12, 1: 12, 2: 8, 3: 7, 5: 5, 8: 2, 9: 12, 16: 12, 17: None, 18: 8, 24: 8, 25: 12, 32: 12, 33: None, 34: 8, 40: 8, 44: 12, 48: 12, 49: None}
    check({k: se.thin_floor_lift(k) for k in want} == want, "the height for each lower edge", {k: se.thin_floor_lift(k) for k in want})
    # (from the game's code, a sign for each px from 8 under the top to 24 over it: # stands, . falls)
    rows = {-5: ".########........########........", 0: ".########........########........", 5: ".............#...............#...", 8: "..........#...............#......",
            9: ".#########.......#########.......", 16: ".########........########........", 17: "." * 33, 18: "#...............#...............#",
            20: "#.............###.............###", 24: "#.........#######.........#######", 25: "#" * 33, 26: ".###############.###############.", 30: ".###########.....###########.....",
            32: ".#########.......#########.......", 40: "#.........#######.........#######", 48: ".#########.......#########......."}
    got = {k: "".join(".#"[se.stands_on_thin_floor(k, up)] for up in range(-8, 25)) for k in rows}
    check(got == rows, "who stands from where", [(k, got[k]) for k in rows if got[k] != rows[k]])
    # (from 93 to 141 px over it, from the same: the game's first look ends 100 px under the enemy)
    far = {-5: "###############.......########........########...", 7: "..........########........########........#######", 11: "##############........########........########...",
           17: "................########........########........#", 20: ".............########........########........####", 27: "##############........########........########...",
           40: ".........########........########........########"}
    got = {k: "".join(".#"[se.stands_on_thin_floor(k, up)] for up in range(93, 142)) for k in far}
    check(got == far, "... and from farther up", [(k, got[k]) for k in far if got[k] != far[k]])
    check(all(se.stands_on_thin_floor(k, up) for k in range(-7, 65) for up in range(420, 440)), "... from higher than both looks reach it falls and lands")
    check(all(se.thin_floor_lift(k) is None or 2 <= se.thin_floor_lift(k) <= 12 and se.stands_on_thin_floor(k, se.thin_floor_lift(k)) for k in range(-7, 65)), "from its new place it stands")
    lv = se.complete(level(library_enemy(enemylib.ASSETS)))
    _, recipe = ce.placeholders(lv)
    me = ce.PLACEHOLDER % 0
    top, gate = 10 * 16, 0x4000
    codes = [0x21, 0x29, 0x23, 0x2B, 0x01, 0x31, 0x03, 0x25, 0x41, 0x00]
    places = [(c, 1, me) for c in range(len(codes))] + [(0, u, me) for u in (0, 2, 9, 12, 17, 40, -1, -8, -12)] + [(0, 1, "zombi"), (len(codes), 1, me)]

    def built(wide):
        dst, _ = package(tmp, recipe)
        st = os.path.join(dst, "data", "stage")
        w, h = 600 if wide else 20, 700 if wide else 20
        at = 560 * 16 if wide else 0   # (a wide level: past 8191 px, where the words are longer)
        cells = [[0x0100] * w for _ in range(h)]
        for c, v in enumerate(codes):
            cells[(at + top) // 16][c] = 0x0300 | v   # (0x03: a room's number is no floor)
        with open(os.path.join(st, "stage31_00_hit.hit2"), "wb") as f:
            f.write(Hit2(w, h, cells, []).serialize(recompute_rooms=False))
        sf = SetFile(players=[(10, 10)], enemies=[Enemy(x_word(c * 16 + 15, k & 1), y_word(at + top - u, gate if k % 3 == 0 else 0), n) for k, (c, u, n) in enumerate(places)],
                     spawners=[Spawner(0, at + top - 1, 40, at + top - 1, me)], wide=wide)
        for f_ in ("stage31_00_set.dat", "stage31_00_set_hard.dat", "survival_set.dat"):
            with open(os.path.join(st, f_), "wb") as f:
                f.write(sf.serialize())
        return dst, at, sf

    for wide in (False, True):
        dst, at, sf = built(wide)
        real = se.lift_off_thin_floors
        se.lift_off_thin_floors = lambda *a: False
        try:   # (as tools from before it installed the level)
            ce.finalize(dst, 31, tempfile.mkdtemp(dir=tmp))
        finally:
            se.lift_off_thin_floors = real
        st = os.path.join(dst, "data", "stage")
        files = [f for f in sorted(os.listdir(st)) if f.endswith(".dat") and "_set" in f]
        old = {f: open(os.path.join(st, f), "rb").read() for f in files}
        edge = se.read_file(dst)[0]["box"][3]
        lift = se.thin_floor_lift(edge)
        check(len(files) == 3 and lift, "three set files, and it can stand there", (files, lift))
        top_dir = os.path.dirname(dst)
        doc = open(os.path.join(dst, se.FILE), "rb").read()
        for key in ("hangs", "object"):   # (one that hangs in the air, a thing)
            d = json.loads(doc)
            d["enemies"][0][key] = True
            with open(os.path.join(dst, se.FILE), "w", encoding="utf-8") as f:
                json.dump(d, f)
            check(dst not in se.refresh_thin_floors(top_dir) and all(open(os.path.join(st, f), "rb").read() == old[f] for f in files), "one with %r stays" % key)
        with open(os.path.join(dst, se.FILE), "wb") as f:
            f.write(doc)
        check(dst in se.refresh_thin_floors(top_dir), "a level installed before: put right at the next start")
        new = {f: open(os.path.join(st, f), "rb").read() for f in files}
        for f in files:
            a, b = SetFile.parse(old[f]), SetFile.parse(new[f])
            moved = {k: at + top - y_px(q.y) for k, (o, q) in enumerate(zip(a.enemies, b.enemies)) if o != q}
            want = {k: lift for k, (c, u, n) in enumerate(places) if n == me and c < 4 and u >= -7 and not se.stands_on_thin_floor(edge, u)}
            check(moved == want and {0, 1, 2, 3} < set(want), "%s: who would fall through the four thin floors, nobody else" % f, (moved, want))
            for k in moved:
                b.enemies[k].y = a.enemies[k].y
                check(SetFile.parse(new[f]).enemies[k].y & 0xC000 == a.enemies[k].y & 0xC000, "its solo / co-op bits stay")
            check(b.serialize() == old[f], "%s: nothing else of the file changed" % f)
        check(dst not in se.refresh_thin_floors(top_dir), "once")
        again, _, _ = built(wide)
        ce.finalize(again, 31, tempfile.mkdtemp(dir=tmp))
        check({f: open(os.path.join(again, "data", "stage", f), "rb").read() for f in files} == new, "an install today writes the same files")
    with open(os.path.join(st, "stage31_00_hit.hit2"), "wb") as f:
        f.write(b"*HT*")
    with open(os.path.join(st, files[0]), "wb") as f:
        f.write(old[files[0]])
    check(dst not in se.refresh_thin_floors(top_dir) and se.refresh_thin_floors(os.path.join(tmp, "nowhere")) == [], "a damaged level is left alone")


def thin_floor_rules(tmp):
    print("---- ... with other floors near it, and the level's rules, which name a placement by its place")
    from hodlib.stage import Hit2, x_px, x_word, y_px, y_word
    e = level(library_enemy(enemylib.ASSETS))
    _, recipe = ce.placeholders(se.complete(e))
    dst, _ = package(tmp, recipe)
    st, me, top = os.path.join(dst, "data", "stage"), ce.PLACEHOLDER % 0, 20 * 16
    # (columns: the platform alone; with a half block of the level's own 4 cells over it; with a block right on it; twice, one on the other;
    #  twice, 7 cells apart; 3 cells over the ground)
    cells = [[0x0100] * 8 for _ in range(30)]
    for c, there in enumerate(({20: 0x21}, {20: 0x21, 16: 0x12}, {20: 0x21, 19: 0x03}, {20: 0x21, 19: 0x21}, {10: 0x21, 17: 0x21}, {20: 0x21, 23: 0x03})):
        for r, v in there.items():
            cells[r][c] |= v
    with open(os.path.join(st, "stage31_00_hit.hit2"), "wb") as f:
        f.write(Hit2(8, 30, cells, []).serialize(recompute_rooms=False))
    # (from the game's code, its place 8 to 15 px under the upper one's top, in the empty half: . is left alone, most of them stand on the upper one; m drops)
    lifted, want = se._thin_floors(dst, "stage31_00_set.dat"), {3: "m.mmmmmm", 8: "...mmm.m", 20: "...mmmmm", 24: ".......m", 40: ".......m"}
    got = {k: [lifted(4 * 16 + 8, 10 * 16 + q, k) for q in range(8, 16)] for k in want}
    check({k: "".join(".m"[y is not None] for y in v) for k, v in got.items()} == want and
          all(y in (None, 17 * 16 - se.thin_floor_lift(k)) for k, v in got.items() for y in v), "who stands on the upper of two platforms isn't put onto the lower one", got)
    got = {c: [lifted(c * 16 + 8, 23 * 16 - 40 - q, 40) for q in range(1, 7)] for c in (0, 5)}   # (1 to 6 px over that ground, 40 px from its place to its feet)
    check(got == {0: [top - 8] * 6, 5: [None] * 6} and lifted(5 * 16 + 8, top - 9, 40) == top - 8, "one that is put on the ground under a platform which crosses its body stays there", got)
    own = lambda c, up, n=me, gate=0: Enemy(x_word(c * 16 + 8), y_word(top - up, gate), n)  # noqa: E731
    first, _ = package(tmp, recipe)
    ce.finalize(first, 31, tempfile.mkdtemp(dir=tmp))
    edge = se.read_file(first)[0]["box"][3]
    low, far, stands = (next(u for u in ups if se.stands_on_thin_floor(edge, u) == on) for ups, on in ((range(1, 17), False), (range(101, 140), False), (range(101, 140), True)))
    normal = [own(0, low, gate=0x4000), own(0, low, "zombi"), own(1, 64 + low), own(2, -1), own(3, 8), own(0, far), own(0, stands)]
    for f_, enemies in (("stage31_00_set.dat", normal), ("stage31_00_set_hard.dat", [own(0, 12), own(0, low, "zombi")])):
        with open(os.path.join(st, f_), "wb") as f:
            f.write(SetFile(players=[(10, 10)], enemies=enemies).serialize())
    ce.finalize(dst, 31, tempfile.mkdtemp(dir=tmp))
    entry = se.read_file(dst)[0]
    now, lift = [top - y_px(o.y) for o in SetFile.parse(open(os.path.join(st, "stage31_00_set.dat"), "rb").read()).enemies], se.thin_floor_lift(edge)
    check(entry["box"][3] == edge and now == [lift, low, 64 + low, -1, 8, lift, stands], "with another floor over it, or no room there, it stays; from far up it is moved too", (edge, low, far, stands, now))
    place = lambda up, gate=0, c=0: {"x": x_word(c * 16 + 8, 1), "y": y_word(top - up, gate)}  # noqa: E731
    rows = [dict(place(low, 0x4000), kind="need", name="*"), dict(place(low), kind="need", name="zombi"), dict(place(64 + low, c=1), kind="gate", gate=2, name="*"),
            dict(place(12), kind="need", name="*", layer="hard"), dict(place(far), kind="tag", name="*", layer="normal")]
    got = se.lifted_rows(dst, rows)
    check(got == [dict(rows[0], y=y_word(top - lift, 0x4000))] + rows[1:4] + [dict(rows[4], y=y_word(top - lift))], "its rules go with it, all others stay", got)
    # (another enemy with that place on Hard, which stands there: a row for each difficulty)
    with open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8") as f:
        r = json.load(f)
    r["installed"]["enemies"].append({"id": "b", "name": "B", "game_name": "DLL_Other", "script": True})
    with open(os.path.join(dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
        json.dump(r, f)
    from hodlib.scratch import scriptkind
    scriptkind.write(dst, [dict(entry, uuid="11111111-2222-4333-8444-555555555555", record="DLL_Other", box=entry["box"][:3] + [25])])
    with open(os.path.join(st, "stage31_00_set_hard.dat"), "wb") as f:
        f.write(SetFile(players=[(10, 10)], enemies=[own(0, low, "DLL_Other")]).serialize())
    got = se.lifted_rows(dst, rows[:1])
    check(got == [dict(rows[0], y=y_word(top - lift, 0x4000), layer="normal"), dict(rows[0], layer="hard")], "one place with two enemies: a row for each difficulty", got)
    check(se.lifted_rows(dst, rows[:1], "hard") == rows[:1] and se.lifted_rows(None, rows) is rows and se.lifted_rows(os.path.join(tmp, "nowhere"), rows) == rows, "a room's enemies by its difficulty; no level: as they are")
    with open(os.path.join(st, "stage31_00_set.dat"), "wb") as f:
        f.write(b"SSD*")
    check(se.lifted_rows(dst, rows) == rows, "a damaged one: as they are")


def shot_ways(tmp):
    print("---- shots that brake, that are struck away, and more of them")
    from editor import enemymaker as M
    from hodlib import enemychecks
    from hodlib.scratch import ownedit, scriptkind
    old = enemylib.load(EID)
    own = copy.deepcopy(old["own"])
    own["shots"] = [{k: v for k, v in s.items() if k not in ("gravity", "power")} for s in own["shots"]]
    plain = ownedit.validate(own)
    ways = lambda *more, **top: dict(own, shots=[dict(s, **m) for s, m in zip(own["shots"], more)], **top)   # noqa: E731
    check(ownedit.validate(ways({"keeps_ahead": 1, "struck": None}, {}, limits={})) == plain and se.needs(plain) == [], "nothing said: nothing written, nothing asked for")
    v = ownedit.validate(ways({"keeps_ahead": 0.98 ** 60, "gravity": -675}, {"struck": "end"}, limits={"shots_a_second": 60, "shots_a_frame": 12}))
    check(v["shots"][0]["keeps_ahead"] == 0.297553 and v["shots"][1]["struck"] == "end" and v["limits"] == {"shots_a_frame": 12, "shots_a_second": 60} and
          v["v"] == ownedit.V_FALL and ownedit.validate(v) == v, "kept as they are, and older tools refuse it", v)
    hot = ownedit.validate(ways({"element": ["poison", "fire", "fire"]}, {"element": []}, touch_element=["stone"], attack_element=["ice", "slash"]))
    check([s.get("element") for s in hot["shots"][:2]] == [["fire", "poison"], []] and hot["touch_element"] == ["stone"] and hot["attack_element"] == ["slash", "ice"] and
          hot["v"] == ownedit.V_FALL and ownedit.validate(hot) == hot, "of what kinds it hurts: each once, in one order", hot)
    check([f for f, _ in se.needs(hot)] == ["enemy-attack-element"], "what that needs of the game", se.needs(hot))
    for one in (ways({"element": []}, {}), ways({}, {}, touch_element=["dark"]), ways({}, {}, attack_element=["dark"])):
        check([f for f, _ in se.needs(ownedit.validate(one))] == ["enemy-attack-element"], "each of the three asks for it")
        refused(lambda one=one: ownedit.prepare(one), "only a newer OpenHoD", "the old way, that builds it", ownedit.OwnEditError)
    check(ownedit.validate(ways({"element": ["slash"]}, {"element": None}, touch_element=[], attack_element=None)) == plain, "what it is without: not written")
    for bad in ({"touch_element": "fire"}, {"attack_element": ["water"]}, {"touch_element": [256]}, {"attack_element": {"fire": 1}}):
        refused(lambda bad=bad: ownedit.validate(ways({}, {}, **bad)), "is a list of: slash", "refused: %s" % bad, ownedit.OwnEditError)
    refused(lambda: ownedit.validate(ways({"element": ["Fire"]}, {})), "is a list of: slash", "refused: a name in capitals", ownedit.OwnEditError)
    ends = ownedit.validate(ways({"ends_with_enemy": True}, {"ends_with_enemy": False}))
    check(ends["shots"][0]["ends_with_enemy"] is True and "ends_with_enemy" not in ends["shots"][1] and ends["v"] == ownedit.V_FALL and ownedit.validate(ends) == ends and
          [f for f, _ in se.needs(ends)] == ["enemy-shot-ends-with-enemy"], "a shot that ends with its enemy", ends["shots"])
    refused(lambda: ownedit.prepare(ends), "only a newer OpenHoD", "the old way, that builds it", ownedit.OwnEditError)
    refused(lambda: ownedit.validate(ways({"ends_with_enemy": 1}, {})), "true or false", "refused: a number", ownedit.OwnEditError)
    v = ownedit.validate(dict(v, touch_element=["poison"], attack_element=["fire"], shots=[dict(v["shots"][0], element=["ice"], ends_with_enemy=True), dict(v["shots"][1], element=[]), *v["shots"][2:]]))
    names = ("enemy-shot-fall", "enemy-shot-brakes", "enemy-shot-struck", "enemy-shot-ends-with-enemy", "enemy-attack-element")
    check(tuple(f for f, _ in se.needs(v)) == names, "what it needs of the game", se.needs(v))
    same = ownedit.validate(ways({"struck": "end"}, {"struck": "pass"}))
    check(se.needs(same) == [], "\"struck\" as its \"hit\": no newer game", se.needs(same))
    for bad, part in ((ways({"keeps_ahead": 1.5}, {}), "from 0 to 1"), (ways({"keeps_ahead": True}, {}), "from 0 to 1"), (ways({"struck": "yes"}, {}), "struck is"), (ways({}, {}, limits={"shots": 5}), "its limits are"),
                      (ways({}, {}, limits=[]), "its limits are"), (ways({}, {}, limits={"shots_a_frame": -1}), "whole number"), (ways({}, {}, limits={"shots_a_frame": 1.5}), "whole number")):
        refused(lambda bad=bad: ownedit.validate(bad), part, "refused: %s" % part, ownedit.OwnEditError)
    refused(lambda: ownedit.prepare(ways({"struck": "pass"}, {}, limits={})), "only a newer OpenHoD", "the old way, that builds it", ownedit.OwnEditError)

    enemylib.save(dict(old, own=v))
    try:
        lv = se.complete(level(enemylib.load(EID)))
        _, recipe = ce.placeholders(lv)
        p = pack(tmp, package(tmp, recipe)[0])
        content = tempfile.mkdtemp(dir=tmp)
        global FEATURES
        have, FEATURES = FEATURES, FEATURES | set(names)
        try:
            f = chapterpack.install(p, content, os.path.join(tmp, "headers"), 25, 17)["folder"]
            g, inst = se.read_file(f)[0], ce._installed_enemies(f)[0]
            check(g["shots"][0]["keeps_ahead"] == 0.297553 and g["shots"][0]["gravity"] == -675 and "struck" not in g["shots"][0] and g["shots"][1]["struck"] == "end" and
                  g["script"]["limits"] == {"shots_a_frame": 12, "shots_a_second": 60}, "what the game reads", g)
            check(g["touch_element"] == ["poison"] and g["attack_element"] == ["fire"] and [s.get("element") for s in g["shots"][:2]] == [["ice"], []] and
                  [s.get("ends_with_enemy") for s in g["shots"][:2]] == [True, None], "and of what kinds it hurts, and what ends with it", g)
            check(inst["needs"] == list(names), "the install says what it needs", inst)
            for lacks, part in (("enemy-shot-brakes", "brakes ahead: it needs a newer OpenHoD"), ("enemy-shot-struck", "in its own way: it needs a newer OpenHoD"),
                                ("enemy-attack-element", "hurts with an element")):
                FEATURES = have | set(names) - {lacks}
                refused(lambda: chapterpack.install(p, content, os.path.join(tmp, "headers"), 26, 18), part, "a game without %s" % lacks)
        finally:
            FEATURES = have
    finally:
        enemylib.save(dict(old, version=enemylib.load(EID)["version"]))
    lua = 'local e = hod.enemy("spitter")\nfunction e.states.go(me)\n  me:shoot("spit")\nend\n'
    said = lambda **k: [q.text for q in enemychecks.check(lua, None, limits=k or None) if "me:shoot" in q.text]   # noqa: E731
    check("at most 8 shots" in said()[0] and "at most 20 shots" in said(shots_a_second=20)[0] and said(shots_a_second=60) == [], "the check of a script knows its limits", said())
    far = lambda at: [q.level for q in enemychecks.check('local e = hod.enemy("spitter")\nfunction e.states.go(me)\n  me:shoot("spit", {%s})\n  me:wait(1)\nend\n' % at, None) if "always left out" in q.text]   # noqa: E731
    check(far("x = 600") == far("x = 5, y = -512.5") == ["warning"] and far("x = 512, y = -512") == far("x = me:dx(\"player\")") == [], "a shot written too far away is said", far("x = 600"))
    script, _ = M.script_of({"lua": lua, "base": "own", "own": {"own": v}})
    check(script.limits == v["limits"], "and so does the preview", script.limits)


def parts(tmp):
    print("---- an enemy with parts: more bodies that its script moves")
    from editor import enemymaker as M
    from hodlib import enemyai, enemychecks, enemyrun
    from hodlib.scratch import ownedit, scriptkind
    old = enemylib.load(EID)
    plain = ownedit.validate(old["own"])
    rows = [{"name": "sword", "count": 16, "anim": 1, "turned": 2, "hp": 1}, {"name": "shield", "count": 4, "anim": 0, "hp": 30.5, "hurts": False, "hittable": True}]
    v = ownedit.validate(dict(old["own"], parts=rows))
    check(v["parts"] == [rows[0], {"name": "shield", "count": 4, "anim": 0, "hp": 30.5, "hurts": False}] and v["v"] == ownedit.V_FALL and ownedit.validate(json.loads(json.dumps(v)))["parts"] == v["parts"],
          "kept, and older tools refuse it", v.get("parts"))
    check(ownedit.validate(dict(old["own"], parts=[])) == plain and ownedit.PARTS_FEATURE in [f for f, _ in se.needs(v)] and ownedit.PARTS_FEATURE not in [f for f, _ in se.needs(plain)],
          "none: nothing written, nothing asked for")
    e = scriptkind.entry(v, "u", "x", None, "p", packed=type("P", (), {"frames": [type("F", (), {"hitboxes": None})] * 99}), sounds=("squeal",))
    check([p["anim"] for p in e["parts"]] == [e["anims"][1]["name"], e["anims"][0]["name"]] and e["parts"][0]["turned"] == 2, "the game gets the animation's name", e["parts"])
    for bad, part in (({}, "are a list"), ([dict(rows[0], name="Sword")], "small letters"), ([rows[0], rows[0]], "are called"), ([dict(rows[0], count=0)], "count"), ([dict(rows[0], count=True)], "count"), ([dict(rows[0], anim=99)], "animation"),
                      ([dict(rows[0], turned=99)], "not so many animations"), ([dict(rows[0], hp=0)], "hp is"), ([dict(rows[0], hp="1")], "hp is"), ([dict(rows[0], hurts=1)], "hurts is"), ([dict(rows[0], power=2)], "damaged"),
                      ([{"name": "sword"}], "")):
        refused(lambda bad=bad: ownedit.validate(dict(old["own"], parts=bad)), part, "refused: %s" % (part or "a row without its numbers"), ownedit.OwnEditError)
    lua = ('local e = hod.enemy("spitter")\ne.values = {broke = 0, hit = 0}\nfunction e.states.go(me)\n  for i = 1, 16 do me:part_move("sword", i, i, -2 * i, 400) me:part_show("sword", i, true) end\n'
           '  me:part_show("shield", 1, true)\n  if me:part_was_broken("sword", 3) then me.broke = me.broke + 1 end\n  if me:part_was_hit("shield", 1) then me.hit = me.hit + 1 me:say("left " .. me:parts_left("sword") .. " " .. '
           'me:part_hp("shield", 1) .. " " .. me:part_x("sword", 5) .. " " .. me:part_turn("sword", 5) .. " " .. me.broke) end\nend\n')
    script, kind = M.script_of({"lua": lua, "base": "own", "own": {"own": v}})
    check(script.parts == v["parts"] and kind.parts == ["sword", "shield"] and not [p for p in enemychecks.check(lua, kind) if p.level == "error"], "its script may name them")
    wrong = [p.text for p in enemychecks.check(lua.replace('was_broken("sword"', 'was_broken("sord"'), kind) if p.level == "error"]
    check(wrong and 'no part "sord"; did you mean "sword"' in wrong[0], "a wrong name is said", wrong)
    if enemyrun.available():
        host = enemyai.SimHost()
        host.part_rows = script.parts
        with enemyrun.Session(script) as s:
            ends = [s.step(host)]
            host.strike_part(2, 5), host.strike_part(16, 5), host.strike_part(17, 5)   # (the last one isn't shown)
            ends += [s.step(host) for _ in range(3)]
        said = [ev[1] for ev in host.events if ev[0] == "say"]
        check(ends == ["RAN"] * 4 and said == ["left 15.0 25.5 5.0 40.0 1"], "blows in the preview's room: told once", (ends, said, s.log[-3:]))


def lets_go(tmp):
    print("---- an enemy that lets go others")
    from editor import enemymaker as M
    from hodlib import enemyai, enemychecks, enemyrun, gamenames
    from hodlib.scratch import ownedit
    old = enemylib.load(EID)
    plain = ownedit.validate(old["own"])
    child = "7a1c2f3e-5b6d-4e8f-9a0b-1c2d3e4f5a6b"
    rows = [{"name": "owl", "enemy": child.upper(), "at": [12, -40], "at_once": 1}, {"name": "flea", "enemy": "game:enemy/fleaman", "at_once": 100000}]
    v = ownedit.validate(dict(old["own"], lets_go=rows))
    check(v["lets_go"] == [{"name": "owl", "enemy": child, "at": [12, -40], "at_once": 1}, {"name": "flea", "enemy": "game:enemy/fleaman", "at": [0, 0], "at_once": 100000}]
          and v["v"] == ownedit.V_FALL and ownedit.validate(json.loads(json.dumps(v)))["lets_go"][1]["at_once"] == 100000, "kept, and older tools refuse it", v.get("lets_go"))
    check(ownedit.validate(dict(old["own"], lets_go=[])) == plain and ownedit.LETS_GO_FEATURE in [f for f, _ in se.needs(v)] and ownedit.LETS_GO_FEATURE not in [f for f, _ in se.needs(plain)],
          "none: nothing written, nothing asked for")
    w = ownedit.validate(dict(old["own"], lets_go=[dict(rows[0], ends_with_parent=True), dict(rows[1], ends_with_parent=False)]))
    check(w["lets_go"] == [dict(v["lets_go"][0], ends_with_parent=True), v["lets_go"][1]] and ownedit.ENDS_FEATURE in [f for f, _ in se.needs(w)] and ownedit.ENDS_FEATURE not in [f for f, _ in se.needs(v)],
          "one that ends with its parent asks for a build that knows it", w["lets_go"])
    from hodlib.scratch import scriptkind
    check([r.get("ends_with_parent") for r in scriptkind.entry(w, "u", "x", None, "p", packed=type("P", (), {"frames": [type("F", (), {"hitboxes": None})] * 99}), sounds=("squeal",))["lets_go"]] == [True, None], "and the game reads it")
    for bad, part in (({}, "are a list"), ([{"name": "Owl", "enemy": child, "at_once": 1}], "small letters"), ([rows[0], rows[0]], "are called"), ([{"name": "owl", "enemy": "owl", "at_once": 1}], "UUID or a game name"),
                      ([{"name": "owl", "enemy": "game:enemy/owl", "at_once": 1}], "UUID or a game name"), ([{"name": "owl", "enemy": child}], "at_once"), ([{"name": "owl", "enemy": child, "at_once": 0}], "at_once"),
                      ([{"name": "owl", "enemy": child, "at_once": True}], "at_once"), ([{"name": "owl", "enemy": child, "at_once": 1, "when": 1}], "damaged"), ([dict(rows[0], ends_with_parent=1)], "ends_with_parent")):
        refused(lambda bad=bad: ownedit.validate(dict(old["own"], lets_go=bad)), part, "refused: %s" % part, ownedit.OwnEditError)

    lua = 'local e = hod.enemy("spitter")\nfunction e.states.go(me)\n  if me:let_go_alive("owl") == 0 then me:let_go("owl", {y = -40}) end\nend\n'
    script, kind = M.script_of({"lua": lua, "base": "own", "own": {"own": v}})
    check(script.lets_go == ["owl", "flea"] and kind.lets_go == ["owl", "flea"] and not [p for p in enemychecks.check(lua, kind) if p.level == "error"], "its script may name them")
    wrong = [p.text for p in enemychecks.check(lua.replace('go("owl"', 'go("owk"'), kind) if p.level == "error"]
    check(wrong == ['me:let_go: this enemy lets no "owk" go; did you mean "owl"?'], "and no other", wrong)
    host = enemyai.SimHost()
    check([host.ext(50, [0, 0, 0, 0]), host.ext(50, [0, 0, 0, 0]), host.ext(51, [0]), host.ext(51, [1]), host.ext(50, [1, 0, 0, 0])] == [1, 0, 1, 0, 1] and host.events == [("let_go", 0), ("let_go", 1)], "the preview lets the first of each go", host.events)

    other = dict(copy.deepcopy(old), id="zowl1", uuid=child, name="Owl")
    other["own"].update(name="DLL_ZOWL1", stem="zowl1")
    other["own"].pop("boss")
    enemylib.save(dict(old, own=v))
    try:
        lv = level(enemylib.load(EID))
        full = se.complete(lv)
        check(len(full["custom_enemies"]) == 1 and [t for t in se.let_go_missing(full) if "(owl)" in t] and len(se.let_go_missing(full)) == 1, "one that is nowhere is said, one of the game's isn't", se.let_go_missing(full))
        check(se.with_let_go(dict(full, normal={"enemies": []})) == dict(full, normal={"enemies": []}), "a parent that isn't placed brings nobody")
        made = enemylib.save(other)
        try:
            lv = se.complete(level(enemylib.load(EID)))
            got = lv["custom_enemies"]
            check(len(got) == 2 and got[1]["library"]["uuid"] == child and se.def_of(got[1]) and se.let_go_missing(lv) == [] and len(level(enemylib.load(EID))["custom_enemies"]) == 1, "the other one comes along from the library", [e.get("id") for e in got])
            check(ce.placed_ids(lv) == {"a", got[1]["id"]} and got[1]["id"] == "go7a1c2f3e5b", "and reaches the game without being placed", ce.placed_ids(lv))
            check(enemylib.lets_go_too(EID) == "It lets go Owl, which is not in this file: export it too" and enemylib.lets_go_too("zowl1") == "", "an export names it", enemylib.lets_go_too(EID))
            # one step only: what is let go lets nobody go
            third = dict(copy.deepcopy(old), id="zthd1", uuid="7a1c2f3e-5b6d-4e8f-9a0b-1c2d3e4f5a6c", name="Third")
            third["own"].update(name="DLL_ZTHD1", stem="zthd1")
            chain = dict(copy.deepcopy(enemylib.load("zowl1")))
            chain["own"]["lets_go"] = [{"name": "third", "enemy": third["uuid"], "at_once": 1}]
            enemylib.save(chain)
            enemylib.save(third)
            try:
                two = level(enemylib.load(EID))
                two["custom_enemies"].append(dict(enemylib.to_level(enemylib.load("zowl1"))[0], id="b"))
                got = se.complete(two)
                check([e["name"] for e in got["custom_enemies"]] == [old["name"], "Owl"] and se.let_go_missing(got) == [], "a chain ends after one step", [e["name"] for e in got["custom_enemies"]])
                two["normal"]["enemies"].append({"name": "@b"})
                check([e["name"] for e in se.complete(two)["custom_enemies"]] == [old["name"], "Owl", "Third"], "placed itself, it brings its own", se.complete(two)["custom_enemies"])
                os.remove(enemylib.path("zthd1"))
                check([t for t in se.let_go_missing(se.complete(two)) if "(third)" in t], "and one that is nowhere is said")
                real = ce.script_spawned_ids
                ce.script_spawned_ids = lambda p: {e["id"] for e in p.get("custom_enemies") or [] if e.get("id") == "b"}
                two["normal"]["enemies"].pop()
                try:
                    check([t for t in se.let_go_missing(se.complete(two)) if "(third)" in t], "also when the level's script calls its parent in")
                finally:
                    ce.script_spawned_ids = real
            finally:
                if os.path.exists(enemylib.path("zthd1")):
                    os.remove(enemylib.path("zthd1"))
                enemylib.save(dict(other, version=enemylib.load("zowl1")["version"]))
            # an item of a mod that only the one from the library drops: in the level's item map
            from hodlib import levelrefs
            item, giver = "11111111-aaaa-4bbb-8ccc-222222222222", "33333333-aaaa-4bbb-8ccc-444444444444"
            enemylib.save(dict(enemylib.load("zowl1"), common=levelrefs._word("consumable", 900), common_chance=10))
            real, levelrefs.NUMBERS = levelrefs.NUMBERS, lambda: {"at": {item: ("consumable", 900)}, "items": {item: {"name": "Feather", "mod_uuid": giver, "mod_title": "Birds"}}}
            try:
                lone = level(enemylib.load(EID))
                got = levelrefs.complete(lone)
                check(list(got.get("item_slots") or {}) == [item] and [m["uuid"] for m in levelrefs.item_mods(got["item_slots"])] == [giver] and "item_slots" not in lone,
                      "what it drops is written down, and whose it is", got.get("item_slots"))
            finally:
                levelrefs.NUMBERS = real
            enemylib.save(dict(other, version=enemylib.load("zowl1")["version"]))
            again = se.complete(lv)
            check(len(again["custom_enemies"]) == 2, "once")
            older = level(enemylib.load(EID))
            older["custom_enemies"].append(dict(enemylib.to_level(enemylib.load("zowl1"))[0], id="b"))
            older["custom_enemies"][1]["library"].pop("uuid")
            older = se.complete(older)
            check([e["id"] for e in older["custom_enemies"]] == ["a", "b"] and ce.placed_ids(older) == {"a", "b"}, "one that the level has with a link from before UUIDs isn't taken twice", older["custom_enemies"])
            by_level = level(enemylib.load(EID))
            by_level["custom_enemies"].append(dict(enemylib.to_level(enemylib.load("zowl1"))[0], id="b", uuid="0a1b2c3d-1111-4222-8333-444455556666"))
            by_level = se.complete(by_level)
            by_level["custom_enemies"][0]["own"]["def"]["own"]["lets_go"][0]["enemy"] = "0a1b2c3d-1111-4222-8333-444455556666"
            check(len(se.let_go_missing(by_level)) == 1 and child in se.let_go_missing(by_level)[0], "named by the level's UUID: the right one is said", se.let_go_missing(by_level))
            for boss in ("death", "r-queen-medusa", "dracula-2", "dracula-3", "r-the-count"):
                by_level["custom_enemies"][0]["own"]["def"]["own"]["lets_go"][0]["enemy"] = "game:enemy/" + boss
                check(["is a boss" in t for t in se.let_go_missing(by_level)] == [True], "a boss of the game is said: %s" % boss, se.let_go_missing(by_level))
            by_level["custom_enemies"][0]["own"]["def"]["own"]["lets_go"][0]["enemy"] = "game:enemy/medusa-head"
            check(se.let_go_missing(by_level) == [], "a Medusa Head is none", se.let_go_missing(by_level))
            check([se.never_let_go(x) for x in ({"base": "DLL_FcDracula"}, {"base": "DLL_FcDracula", "clone": {"boss": False}}, {"base": "DLL_FCmedusa", "clone": {}}, {"base": "fafni", "boss": False},
                                                {"base": "own", "own": {"thing": True}}, {"base": "own", "own": {}})] == [True, False, False, True, True, False], "copies as the game sees them")
            _, recipe = ce.placeholders(lv)
            p = pack(tmp, package(tmp, recipe)[0])
            content = tempfile.mkdtemp(dir=tmp)
            global FEATURES
            have, FEATURES = FEATURES, FEATURES | {f for f, _ in se.needs(v)}
            try:
                f = chapterpack.install(p, content, os.path.join(tmp, "headers"), 27, 19)["folder"]
                file, inst = {e["uuid"]: e for e in se.read_file(f)}, {o["name"]: o["game_name"] for o in ce._installed_enemies(f)}
                parent = [e for e in file.values() if e.get("lets_go")]
                check(child in file and len(parent) == 1 and parent[0]["lets_go"] == [{"name": "owl", "enemy": child, "at": [12, -40], "at_once": 1, "record": inst["Owl"]},
                      {"name": "flea", "enemy": gamenames.find("enemy", "fleaman").uuid, "at": [0, 0], "at_once": 100000}], "what the game reads: the record that the install made of its own one, the UUID of the game's", (parent, inst))
                FEATURES = FEATURES - {ownedit.LETS_GO_FEATURE}
                refused(lambda: chapterpack.install(p, content, os.path.join(tmp, "headers"), 28, 20), "lets go other enemies: it needs a newer OpenHoD", "a game without it")
            finally:
                FEATURES = have
        finally:
            os.remove(enemylib.path(made["id"] if isinstance(made, dict) else "zowl1"))
    finally:
        enemylib.save(dict(old, version=enemylib.load(EID)["version"]))


def script_names():
    """The script's name is found in every way Lua lets it be written, and a long run of spaces takes no time (was: minutes)."""
    for text, want in (('hod.enemy("x")', "x"), ("hod.enemy 'x'", "x"), ('hod.enemy  (  "x")', "x"), ('hod.enemy"x"', "x"), ('hod.enemy(x)', None)):
        m = se.LUA_ID_RE.search(text)
        check((m and m[1]) == want, "the name in %s" % text, m)
    t = time.time()
    se.LUA_ID_RE.search("--[[ hod.enemy" + " " * 199000 + "]]")
    check(time.time() - t < 2, "199,000 spaces after hod.enemy", "%.1f s" % (time.time() - t))


def huge_pictures(tmp):
    print("---- pictures too large to draw")
    from PIL import Image
    from hodlib.scratch import ownedit
    names = []
    for i in range(8):
        names.append("huge%d.png" % i)
        Image.new("P", (4096, 4096)).save(os.path.join(tmp, names[-1]))
    own = {"images": names, "frames": [{"src": i, "pivot": [0, 0]} for i in range(8)]}
    t = time.time()
    refused(lambda: ownedit.frame_inputs(own, tmp), "too large", "eight pictures of 4096 x 4096", ownedit.OwnEditError)
    check(time.time() - t < 3, "said before they are read (%.1f s)" % (time.time() - t))


def private(tmp, content):
    print("---- on its author's PC: the same as a friend's")
    from modloader import modlist
    e = enemylib.load(EID)
    _, recipe = ce.placeholders(se.complete(level(e)))
    real, prof = ownkind.stage, ce.module_profiles
    ownkind.stage = lambda dst, x, modules=None: dict(x["own"], profiles=["hodfork"])   # (a build of it is here, as it is now)
    ce.module_profiles = lambda *a, **k: {"hodfork": "x"}
    state = enemylib.build_state
    enemylib.build_state = lambda e: {"built": True, "stale": False, "modules": ["hodfork"], "modules_stale": []}
    try:
        mine, notes = package(tmp, recipe, shared=False)
        theirs, _ = package(tmp, recipe)
        check(everything(mine) == everything(theirs) and not notes, "a private package and one for a file: the same files", notes)
        p = pack(tmp, theirs)
        author, friend = os.path.join(tmp, "author"), os.path.join(tmp, "friend")
        os.makedirs(author), os.makedirs(friend)
        os.rename(mine, os.path.join(author, "HoDEditor_31"))
        mine = os.path.join(author, "HoDEditor_31")
        ce.finalize(mine, 31, author)
        r = chapterpack.install(p, friend, os.path.join(tmp, "headers_f"), 31, 7)
        a, b = everything(mine), everything(r["folder"])
        same = sorted(set(a) & set(b))
        check([x for x in same if a[x] != b[x]] == [] and "openhod_enemies.json" in same, "installed at one number: every file both have is the same", [x for x in same if a[x] != b[x]])
        with open(os.path.join(mine, "editor_project.json"), "w") as f:   # (as the editor's install leaves it)
            json.dump(level(e), f)
        from hodlib import levelsettings
        check(levelsettings.package_settings(mine) == levelsettings.package_settings(r["folder"]), "the same settings", (levelsettings.package_settings(mine), levelsettings.package_settings(r["folder"])))
        ha, hb = modlist.game_hash(mine), modlist.game_hash(r["folder"])
        check(ha == hb, "one content hash", sorted(set(modlist._installed_pairs(mine)) ^ set(modlist._installed_pairs(r["folder"]))))
        check(modlist.set_code([{"package": 31, "chapter": 7, "game_sha256": ha}], []) == modlist.set_code([{"package": 31, "chapter": 7, "game_sha256": hb}], []), "one set code")
        toolcaps.has_feature, real_f = (lambda name, exe=None: name != se.FEATURE and name in FEATURES), toolcaps.has_feature
        try:
            refused(lambda: package(tmp, recipe, shared=False), "a projectile that falls", "a game that can't run scripts: a build can't let a shot fall")
            straight = copy.deepcopy(recipe)
            for k in ("gravity", "power"):
                del straight["enemies"][0]["own"]["def"]["own"]["shots"][1][k]
            dst, _ = package(tmp, straight, shared=False)
            r = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
            check("def" not in r["enemies"][0]["own"], "a game that can't run scripts gets the build, as before")
        finally:
            toolcaps.has_feature = real_f
    finally:
        enemylib.build_state = state
        ownkind.stage, ce.module_profiles = real, prof


def everything(folder):
    """{path: bytes} of every file in a folder."""
    return {os.path.relpath(os.path.join(r, f), folder).replace("\\", "/"): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(folder) for f in fs}


def share_packs(tmp, lv):
    print("---- a share pack")
    saved = sharepack.PROJECTS, sharepack.ASSETS
    sharepack.PROJECTS, sharepack.ASSETS = os.path.join(tmp, "projects"), enemylib.ASSETS
    os.makedirs(sharepack.PROJECTS)
    out = os.path.join(tmp, "s.hodlevel.zip")
    try:
        with open(os.path.join(sharepack.PROJECTS, "zz_script.json"), "w") as f:
            json.dump(level(enemylib.load(EID)), f)
        sharepack.export("zz_script", out)
        files = files_of(open(out, "rb").read())
        man, proj = json.loads(files["manifest.json"]), json.loads(files["project.json"])
        check(man["version"] == 15 and proj["format"] == 17 if "format" in proj else man["version"] == 15, "older editors say they are too old", (man, proj.get("format")))
        check(not has_xex(open(out, "rb").read()) and all("assets/" + p in files for p in se.pictures(se.def_of(proj["custom_enemies"][0]))), "its pictures are in, no code", list(files))
        sharepack.ASSETS = os.path.join(tmp, "assets2")
        os.makedirs(sharepack.ASSETS)
        first = se.pictures(se.def_of(proj["custom_enemies"][0]))[0]
        with open(os.path.join(sharepack.ASSETS, first), "wb") as f:   # (another picture of that name is here)
            f.write(b"mine")
        r = sharepack.import_pack(open(out, "rb").read())
        got = json.load(open(os.path.join(sharepack.PROJECTS, r["project"] + ".json")))
        d = se.def_of(got["custom_enemies"][0])
        check(d and r["code_left_out"] == [] and se.pictures(d)[0] != first and all(os.path.isfile(os.path.join(sharepack.ASSETS, p)) for p in se.pictures(d)), "read on another PC", (r, d and se.pictures(d)))
        mine, enemylib.LIB, enemylib.ASSETS = (enemylib.LIB, enemylib.ASSETS), os.path.join(tmp, "nolib"), sharepack.ASSETS
        try:
            check(lm.share_refusal(got) == "", "and may be shared on from there, without the library", lm.share_refusal(got))
            _, recipe = ce.placeholders(se.complete(got))
            package(tmp, recipe)
            check(True, "and builds there")
        except ce.CustomEnemyError as ex:
            check(False, "and builds there", ex)
        finally:
            enemylib.LIB, enemylib.ASSETS = mine
        for bad in ({"v": 1}, {"v": 1, "own": 5}, {"v": 1, "own": {"images": [{}, 3]}}):
            p2 = copy.deepcopy(proj)
            p2["custom_enemies"][0]["own"]["def"] = bad
            r = sharepack.import_pack(zipped(dict(files, **{"project.json": json.dumps(p2)})))
            check(any("Spitter" in s for s in r["skipped"]), "a damaged description (%s): said, the level is read" % json.dumps(bad), r)
        less = {k: v for k, v in files.items() if k != "assets/" + first}
        r = sharepack.import_pack(zipped(less))
        got = json.load(open(os.path.join(sharepack.PROJECTS, r["project"] + ".json")))
        check(not se.def_of(got["custom_enemies"][0]) and any("Spitter" in s and first in s for s in r["skipped"]), "a file that lacks a picture: said", r)
    finally:
        sharepack.PROJECTS, sharepack.ASSETS = saved


def mods(tmp, content):
    print("---- a mod brings one (format 2, \"body\": \"own\")")
    from hodlib import cotmkit, hodmod2, mod2check
    with open(enemylib.export_pack(EID, os.path.join(tmp, "exp")), "rb") as f:
        enemy = f.read()
    check(not has_xex(enemy), "the enemy's file has no code")
    lua2 = enemylib.load(EID)["ai"]["lua"].replace("me:wait(1.5)", "me:wait(3)").encode()
    ids = {n: "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3d%02x" % i for i, n in enumerate(("mod", "plain", "slow", "wasm"))}
    # (an enemy's module: it imports me_play and exports think)
    wasm = (b"\0asm\1\0\0\0" b"\x01\x0b\x02\x60\x02\x7f\x7c\x00\x60\x02\x7f\x7f\x00" b"\x02\x0f\x01\x03hod\x07me_play\x00\x01" b"\x03\x02\x01\x00"
            b"\x07\x09\x01\x05think\x00\x01" b"\x0a\x04\x01\x02\x00\x0b")
    files = {"files/spitter.hodenemy": enemy, "files/slow.lua": lua2, "files/w.wasm": wasm}
    man = {"format": "hodmod", "format_version": 2, "uuid": ids["mod"], "id": "spitters", "version": 1, "enemies": [
        {"id": "spitter", "uuid": ids["plain"], "body": "own", "file": "files/spitter.hodenemy", "name": "Spitter"},
        {"id": "slow", "uuid": ids["slow"], "body": "own", "file": "files/spitter.hodenemy", "name": "Slow Spitter", "description": "Slow.",
         "stats": {"hp": 7, "resist_fire": 50}, "script": "files/slow.lua", "limits": {"shots_a_second": 20}},
        {"id": "wasm", "uuid": ids["wasm"], "body": "own", "file": "files/spitter.hodenemy", "name": "W", "script": "files/w.wasm"}]}

    later = wasm.replace(b"\x02\x0f\x01\x03hod\x07me_play", b"\x02\x16\x01\x03hod\x0eme_shoot_later")
    check(se.waits("me:shoot_later('mud', 1)") and se.waits(None, later) and se.waits("", later) and not se.waits("me:shoot('mud')") and not se.waits(None)
          and not se.waits("me:shoot_later('mud', 1)", wasm), "a shot that waits is seen in Lua and in a module, and asks for a newer game")

    def bad(change, part, what):
        m = copy.deepcopy(man)
        change(m["enemies"][1])
        refused(lambda: hodmod2.parse(m, set(files)), part, what, hodmod2.Mod2Error)
    bad(lambda e: e.update(copy_of="game:enemy/legion"), "one or the other", "own and a copy at once")
    bad(lambda e: e.update(body="mine"), '"own"', "another body")
    bad(lambda e: e.update(file="files/slow.lua"), ".hodenemy file", "another file")
    bad(lambda e: e.update(limits={"shots_an_hour": 1}), "no such key", "a limit that doesn't exist")
    bad(lambda e: e.update(art="files/"), "no such key", "art beside the file")
    mod = hodmod2.parse(man, set(files))
    p = mod2check.shim(mod)
    env = type("E", (), {"scripts": True, "has": lambda self, f: f in self.h})()
    env.h = {se.FEATURE}
    check(mod2check._enemies_why(mod, env) is None, "it needs no module feature", mod2check._enemies_why(mod, env))
    env.h = set()
    check(se.FEATURE in (mod2check._enemies_why(mod, env) or ""), "but a game that runs scripts")
    env.h = {se.FEATURE}
    why = mod2check._enemies_why(mod, env, files)
    env.h = {se.FEATURE, "enemy-shot-fall"}
    check([f for x in mod.enemies for f, _ in se.file_needs(x, files)] == ["enemy-shot-fall"] * len(mod.enemies) and "its enemy spitter has a projectile that falls" in (why or "")
          and "it needs a newer OpenHoD" in why and mod2check._enemies_why(mod, env, files) is None, "what its enemies need is asked in the mod list", why)
    from hodlib import things_art
    things_art.write(enemylib.ASSETS)
    barrel = enemylib.save(enemylib._new_own(thing=True))
    with open(enemylib.export_pack(barrel["id"], os.path.join(tmp, "exp")), "rb") as f:
        got = {"files/barrel.hodenemy": f.read()}
    thing = hodmod2.parse(dict(man, enemies=[{"id": "barrel", "uuid": ids["plain"], "body": "own", "file": "files/barrel.hodenemy", "name": "Barrel"}]), set(got))
    asked = [f for x in thing.enemies for f, _ in se.file_needs(x, got)]
    env.h = {se.FEATURE} | set(asked) - {"maker-objects"}
    why = mod2check._enemies_why(thing, env, got)
    env.h.add("maker-objects")
    check("maker-objects" in asked and "its enemy barrel is an object to pick up" in (why or "") and mod2check._enemies_why(thing, env, got) is None,
          "a mod with an object to throw or break is refused by a game that knows none", (asked, why))
    enemylib.delete(barrel["id"])
    for ext, broken in ((".lua", b""), (".wasm", b""), (".lua", b"\xff\xfe\x00"), (".lua", b"x = '\xed\xa0\x80'")):   # (one bad file never stops the list of mods)
        x = next(iter(mod.enemies))
        y = type("X", (), dict({k: getattr(x, k) for k in ("file", "stats", "limits")}, code="files/bad" + ext))()
        check(se.file_needs(y, dict(files, **{y.code: broken})) == [], "a damaged or empty %s of a mod's enemy: nothing asked, no error" % ext)
    real, mod2check.readiness = mod2check.readiness, lambda *a: 1 / 0
    try:
        st = mod2check.Start.__new__(mod2check.Start)
        try:
            mod2check.Start.__init__(st, env, [(type("P", (), {"m": {"mod2": mod}, "uuid": "u1", "files": files})(), False)])
        except AttributeError:   # (the made-up game has no numbers: past what is looked at here)
            pass
        check("damaged" in st.why["u1"] and "division" in st.why["u1"], "a mod whose look fails is broken by itself, the list goes on", st.why)
    finally:
        mod2check.readiness = real
    spec = cotmkit.spec_of(p, names=cotmkit.pick_names(p))
    check(spec.modules == {} and spec.recipes == [] and cotmkit.targets(None, os.path.join(tmp, "kits"), spec) == [] and p["enemy_kit"]["templates"] == [], "nothing to build, no DLC needed")
    saved = ce.ADDED_MODS_DIR, ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR, ce.mod_turned_on, ce.toolcaps_exe
    ce.ADDED_MODS_DIR, ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR = (os.path.join(tmp, x) for x in ("added", "kits", "builtin"))
    ce.mod_turned_on, ce.toolcaps_exe = (lambda mod: True), (lambda: "x.exe")
    os.makedirs(ce.ADDED_MODS_DIR), os.makedirs(ce.BUILTIN_MODS_DIR)
    try:
        with open(os.path.join(ce.ADDED_MODS_DIR, "spitters.hodmod"), "wb") as f:
            f.write(zipped(dict(files, **{"hodmod.json": json.dumps(man)})))
        # `hodtools check` reads an enemy's own script too; `hodtools pack` checks a .WASM in capitals
        from hodlib import mod2enemies, modcheck, modpack, wasmcheck
        check(mod2enemies.own_problem(mod, files) == "", "hodtools check: its three enemies are right", mod2enemies.own_problem(mod, files))
        mod_file = os.path.join(tmp, "broken.hodmod")
        for name, blob, part in (("files/slow.lua", lua2.replace(b"me:wait(3)", b"me:wiat(3)"), "wiat"), ("files/slow.lua", b"local x = = 1", "slow"), ("files/w.wasm", b"not one", "wasm")):
            with open(mod_file, "wb") as f:
                f.write(zipped(dict(files, **{name: blob, "hodmod.json": json.dumps(man)})))
            r = modcheck.run(mod_file, loader_data=os.path.join(tmp, "no_loader"), exe=os.path.join(tmp, "no.exe"))["result"]
            check(r["status"] == "incompatible" and part in r["reason"] and "no game" not in r["reason"], "hodtools check: a mistake in %s is told" % name, r)
        folder = os.path.join(tmp, "modfolder")
        caps = json.loads(json.dumps(man).replace("files/w.wasm", "files/W.WASM"))
        for name, blob in dict(files, **{"files/W.WASM": b"not one", "files/w.wasm": None, "hodmod.json": json.dumps(caps).encode()}).items():
            if blob is not None:
                os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
                with open(os.path.join(folder, name), "wb") as f:
                    f.write(blob)
        refused(lambda: modpack.pack(folder), "", "hodtools pack: a damaged .WASM in capitals is found", wasmcheck.WasmError)
        cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, files)
        got = {x["name"]: x for x in ce.mod_enemies()}
        check(sorted(got) == ["slow", "spitter", "wasm"] and all(x["ready"] for x in got.values()), "the editor lists them, ready", got)
        check(got["slow"]["values"]["hp"] == 7 and got["spitter"]["values"]["hp"] == 40 and got["spitter"]["boss"], "with their values", got["slow"])
        ens = [{"id": x[0], "base": "mod:spitters/" + x, "name": x, "desc": "", "bestiary": True} for x in ("spitter", "slow", "wasm")]
        lv = {"custom_enemies": ens, "normal": {"enemies": [{"name": "@s"}, {"name": "@w"}]}}
        ens[1]["id"], ens[1]["name"], ens[1]["attack"] = "z", "Mine", 3
        lv["normal"]["enemies"].append({"name": "@z"})
        _, recipe = ce.placeholders(lv)
        dst, _ = package(tmp, recipe)
        inst = ce.finalize(dst, 31, content)
        file = {x["name"]: x for x in se.read_file(dst)}
        by = {o["name"]: o for o in inst}
        check(sorted(file) == ["Mine", "Spitter", "W"] and all(file[n]["record"] == by[n]["game_name"] and se.runs_script(by[n]) for n in file), "a level with all three", (file, inst))
        read = lambda n: open(os.path.join(dst, *file[n]["script"]["file"].split("/")), "rb").read()   # noqa: E731
        check(read("Spitter").decode() == enemylib.load(EID)["ai"]["lua"] and read("Mine") == lua2 and read("W") == wasm, "each with its own script")
        check(file["Mine"]["script"]["limits"] == {"shots_a_second": 20} and [file[n]["uuid"] for n in ("Spitter", "Mine", "W")] == [ids["plain"], ids["slow"], ids["wasm"]],
              "its limits, and the identity the mod gives it", file)
        check(len({os.path.dirname(x["sprite"]) for x in file.values()}) == 3, "folders of their own")
        rec = {ce.record_name(r): ce.record_values(r) for r in ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam31.dat"))}
        check((rec[file["Mine"]["record"]]["hp"], rec[file["Mine"]["record"]]["attack"], rec[file["Spitter"]["record"]]["attack"]) == (7, 3, 14), "the level's values over the mod's over the file's", rec)
        check(not programs(dst) and not os.path.exists(os.path.join(dst, "dll")), "no code")
        out = files_of(open(pack(tmp, dst), "rb").read())
        check(not any("source" in n or n.endswith((".lua", ".wasm", ".opd")) for n in out), "the level's file leaves the enemy to its mod", list(out))
        three = {"custom_enemies": [{"id": x, "base": "mod:spitters/spitter", "name": "spitter", "desc": "", "bestiary": True} for x in "abc"],
                 "normal": {"enemies": [{"name": "@" + x} for x in "abc"]}}
        d3, _ = package(tmp, ce.placeholders(three)[1])
        inst = ce.finalize(d3, 31, content)
        got = se.read_file(d3)
        check(len(got) == 3 and len({x["uuid"] for x in got}) == 3 and {x["record"] for x in got} == {o["game_name"] for o in inst}, "one enemy three times in a level: each copy is there", got)
        # one of the mod's lets go another of the mod's
        global FEATURES
        have, FEATURES = FEATURES, FEATURES | {"enemy-lets-go"}
        old = enemylib.load(EID)
        try:
            enemylib.save(dict(old, own=dict(old["own"], lets_go=[{"name": "slow", "enemy": ids["slow"], "at_once": 2}])))
            with open(enemylib.export_pack(EID, os.path.join(tmp, "exp2")), "rb") as f:
                cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/spitter.hodenemy": f.read()}))
            se._mod_rows.clear()
            alone = {"custom_enemies": ens[:1], "normal": {"enemies": [{"name": "@s"}]}}
            more = se.complete(alone)
            row = {x["name"]: x for x in ce.mod_enemies()}
            check(row["spitter"]["lets_go"] == [{"name": "slow", "enemy": ids["slow"]}], "the editor's list says whom it lets go", row["spitter"].get("lets_go"))
            check([e["base"] for e in more["custom_enemies"]] == ["mod:spitters/spitter", "mod:spitters/slow"] and ["is a boss" in t for t in se.let_go_missing(more)] == [True] and len(alone["custom_enemies"]) == 1, "the other one of the mod comes along, and that it is a boss is said", more["custom_enemies"])
            d4, _ = package(tmp, ce.placeholders(more)[1])
            ce.finalize(d4, 31, content)
            got = {x["uuid"]: x for x in se.read_file(d4)}
            check(set(got) == {ids["plain"], ids["slow"]} and got[ids["plain"]]["lets_go"][0]["enemy"] == ids["slow"] and
                  got[ids["plain"]]["lets_go"][0]["record"] == got[ids["slow"]]["record"], "and the game finds it by its record", got)
        finally:
            enemylib.save(dict(old, version=enemylib.load(EID)["version"]))
            cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, files)
            se._mod_rows.clear()
            FEATURES = have
        os.makedirs(os.path.join(tmp, "c2"))
        shutil.copytree(dst, os.path.join(tmp, "c2", "HoDMod_31"))
        stale = []
        ce.refresh_mod_hosts(os.path.join(tmp, "c2"), stale=stale)
        check(stale == [], "installed as the mod has it", stale)
        cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/slow.lua": lua2 + b"-- new\n"}))
        ce.refresh_mod_hosts(os.path.join(tmp, "c2"), stale=stale)
        check([t for _, t in stale] == ["Slow Spitter"], "the mod changed: that level is told to be installed again", stale)
        for broken in (b"no zip", enemy[:len(enemy) // 2], enemy[:200] + bytes(400) + enemy[600:]):
            refused(lambda: se.read_pack(broken), "not an enemy file" if broken[:2] != b"PK" else "", "a broken enemy file: refused in words", ce.CustomEnemyError)
        evil = zipped(dict(files_of(enemy), **{"assets/x.png": b"XEX2" + bytes(80)}))
        refused(lambda: cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/spitter.hodenemy": evil})), "program", "code in its file: refused", Exception)
        refused(lambda: cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/slow.lua": b"local x ="})), "mistake (line", "a script with a mistake: refused", Exception)
        refused(lambda: cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/w.wasm": b"MZ"})), "WebAssembly", "a program as WebAssembly: refused", Exception)
        refused(lambda: cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, spec, dict(files, **{"files/w.wasm": b"\0asm\1\0\0\0"})), "think", "a module without think: refused", Exception)
    finally:
        ce.ADDED_MODS_DIR, ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR, ce.mod_turned_on, ce.toolcaps_exe = saved


def answers_kept():
    print("---- what the check of a script says is kept, but not that it took too long")
    from hodlib import enemychecks, luaast
    from hodlib.luaenemy import Problem
    own = enemylib.load(EID)["own"]
    ai, calls, keep = enemylib.load(EID)["ai"], [], enemychecks.check
    say = [[Problem(1, "error", luaast.TOO_MUCH)]]   # (with a line or without: enemychecks.check gives both)

    def fake(src, kind=None, *a, **k):
        calls.append(1)
        return say[0]
    enemychecks.check = fake
    se._runs.clear(), se._checked.clear()
    try:
        first = se.script_runs(own, ai, "Spitter", ["squeal"])
        say[0] = []
        check(first is False and se.script_runs(own, ai, "Spitter", ["squeal"]) is True, "a script that was too large on a busy PC is looked at again", (first, len(calls)))
        n = len(calls)
        lua = ai["lua"]
        check(se.problems(own, lua, "Spitter", ["squeal"]) == [] and se.problems(own, lua, "Spitter", ["squeal"]) == [] and len(calls) == n, "a script that was checked isn't checked again", len(calls) - n)
        say[0] = [Problem(3, "error", "wrong")]
        check(se.problems(own, lua + "\n-- 2", "Spitter", ["squeal"]) == ["line 3: wrong"] and se.problems(own, lua, "Spitter", ["other"]) == ["line 3: wrong"], "another text, or other sounds, is")
    finally:
        enemychecks.check = keep
        se._runs.clear(), se._checked.clear()


def lua_copies(tmp):
    print("---- the format of a chapter with a copy whose AI is in Lua")
    for base, extra, old in (("DLL_FCbat", {"clone": {"name": "DLL_Abcde"}}, chapterpack.FORMAT_MODULES), ("zombi", {}, chapterpack.FORMAT_BASEGAME_AI)):
        for level_, want in (("script", old), ("lua", chapterpack.FORMAT_SCRIPT_ENEMIES)):
            d = tempfile.mkdtemp(dir=tmp)
            p = os.path.join(d, *ce.RECIPE.split("/"))
            os.makedirs(os.path.dirname(p))
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"format": 1, "enemies": [dict({"id": "a", "name": "A", "base": base, "ai": {"mode": "replace", "level": level_, "script": "state a:\n    stop\n", "lua": LUA % "idle"}}, **extra)], "art": {}}, f)
            check(chapterpack.recipe_format(d) == want, "%s, AI as %s: format %d" % (base, level_, want), chapterpack.recipe_format(d))


def controls(tmp):
    print("---- the Enemy Maker's controls: all of them in one enemy, in the game; what the page asks; parts when animations change")
    from editor import enemymaker as M
    from hodlib import gamenames
    from hodlib.scratch import ownedit, ownstart
    old = enemylib.load(EID)
    own = copy.deepcopy(old["own"])
    own.pop("boss")
    n = len(own["anims"])
    key = own["anims"][0]["keys"]
    own["anims"] += [{"name": "blade", "keys": key, "loop": True}, {"name": "blade2", "keys": key, "loop": True}, {"name": "fall", "keys": key, "loop": False}]
    own.update(death_anim=n + 2, touch_element=["fire", "poison"], attack_element=["dark"], limits={"shots_a_frame": 12, "shots_a_second": 60},
               lets_go=[{"name": "flea", "enemy": "game:enemy/fleaman", "at": [16, -24], "at_once": 2, "ends_with_parent": True}],
               parts=[{"name": "sword", "count": 4, "anim": n, "hp": 12.5, "turned": 2}])
    own["shots"][0].update(chase={"after": 0.5, "speed": 120, "turn": 180}, ends_with_enemy=True, struck="pass")
    own["shots"][1].pop("gravity", None)
    own["shots"][1].update(slower=40, harmless=0.4, keeps_ahead=0.3, element=["fire"])
    asks = set(M.ABILITIES.values())
    known = {v for k, v in vars(ownedit).items() if k.endswith("_FEATURE")}
    check(asks == known, "the page asks for each thing the data can need", asks ^ known)
    v = ownedit.validate(own)
    check({f for f, _ in se.needs(v)} == asks, "and this enemy needs them all", {f for f, _ in se.needs(v)} ^ asks)
    FEATURES.update(asks)
    enemylib.save(dict(old, own=own))
    try:
        lv = se.complete(level(enemylib.load(EID)))
        _, recipe = ce.placeholders(lv)
        p = pack(tmp, package(tmp, recipe, False)[0])
        f = chapterpack.install(p, tempfile.mkdtemp(dir=tmp), os.path.join(tmp, "headers"), 23, 15)["folder"]
        g = se.read_file(f)[0]
        check(g.get("death_anim") and g.get("parts") and g.get("lets_go") and g["shots"][0].get("chase"), "installed: the game's file has them", g)
    finally:
        FEATURES.difference_update(asks - {FALL, DEATH})
        enemylib.save(old)
    can = se.can_be_let_go()
    titles = {g["enemy"] for g in can["game"]}
    check("game:enemy/fleaman" in titles and not titles & {"game:enemy/" + x for x in ("death", "dracula", "dracula-3", "menace", "legion", "r-the-count", "r-queen-medusa", "bone-pillar")}
          and all(gamenames.by_uuid(g["uuid"]).ref == g["enemy"] for g in can["game"]) and "honeb" in can["never"], "whom the page offers: no boss", sorted(titles))
    # an animation goes ("Start from..."): the parts follow; turned pictures stay only while they stand in a row
    for frames, anim, turned in ((6, 2, 2), (5, 2, None), (2, 0, None)):
        o = {"frames": [{}] * frames, "anims": [{"keys": [[k, 5]]} for k in (0, 1, 3, 5)], "parts": [{"name": "s", "anim": 2, "turned": 2}, {"name": "t", "anim": 1}]}
        ownstart._clamp_anims(o)
        check(o["parts"][0]["anim"] == anim and o["parts"][0].get("turned") == turned and o["parts"][1]["anim"] == 1, "Start from: %d frames left" % frames, o["parts"])
    o = {"parts": [{"name": "s", "anim": 3, "turned": 2}, {"name": "t", "anim": 3}]}
    try:
        ownedit.parts([{"name": "sword", "count": 1, "anim": 0, "hp": 5}], 0)
        said = ""
    except ownedit.OwnEditError as ex:
        said = str(ex)
    assert "it has no animation" in said and "Animations tab" in said, said
    ownedit.parts_follow(o, {0: 0, 3: 1, 4: 3})
    check(o["parts"] == [{"name": "s", "anim": 1}, {"name": "t", "anim": 1}], "no longer in a row: one picture", o)


def main():
    tmp = tempfile.mkdtemp(prefix="hod_scripten_")
    saved = enemylib.LIB, enemylib.ASSETS, ce.module_store, toolcaps.has_feature, toolcaps.is_openhod
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), os.path.join(tmp, "assets")
    os.makedirs(enemylib.ASSETS)
    ce.module_store = lambda root=None: os.path.join(tmp, "store")
    toolcaps.has_feature = lambda name, exe=None: name in FEATURES
    toolcaps.is_openhod = lambda: True
    content = os.path.join(tmp, "content")
    try:
        p, lv = travels(tmp, content)
        loader(content)
        hostile(tmp, content, p)
        forms(tmp)
        script_only(tmp, content)
        death_anims(tmp)
        shot_ends(tmp)
        thin_floors(tmp)
        thin_floor_rules(tmp)
        shot_ways(tmp)
        parts(tmp)
        lets_go(tmp)
        controls(tmp)
        script_names()
        answers_kept()
        lua_copies(tmp)
        huge_pictures(tmp)
        private(tmp, content)
        share_packs(tmp, lv)
        mods(tmp, content)
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.module_store, toolcaps.has_feature, toolcaps.is_openhod = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
