"""A level's own things to pick up, throw and break (hodlib/things.py, things.lua, things_art.py): a new object of the Enemy Maker,
from the library through a chapter into an install; the level's setting; the script a start writes, played in the game's own
script engine by two PCs of one online game (a small stand-in for the game; the real one: C-fork-maker-objects).
No game or DLC is needed.
  .venv/Scripts/python.exe -I tools/hodlib/test_things.py"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "charhost")]
from hodlib import build_package, chapterpack, customenemies as ce, enemylib, levelscript, levelsettings, scriptenemies as se, sharepack, things, toolcaps, version  # noqa: E402
from hodlib.scratch import ownedit  # noqa: E402
from hodlib import test_scriptenemies as base  # noqa: E402

FAILS = []


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (str(detail)[:900],)))
    cond or FAILS.append(what)


MOCK = r"""
local W = { candles = {}, pcs = {}, people = {}, foes = {}, grabs = {} }
local function person(i, x) local p = { index = i, x = x, feet_x = x, feet_y = 200, y = 180, box_left = x - 8, box_right = x + 8, box_top = 160, box_bottom = 200, facing = 1, alive = true } W.people[i] = p return p end
local function move(p, x) p.x, p.feet_x, p.box_left, p.box_right = x, x, x - 8, x + 8 end
local function foe(record, x, y, o) local e = { number = #W.foes, x = x, y = y, alive = true, record = record, object = o ~= false, h = 36 } W.foes[#W.foes + 1] = e return e end
function W.join(i)
  local pc = { i = i, on = {}, strikes = {}, hurts = {}, log = {}, hints = 0, breaks = 0, face = {} }
  for k in pairs(W.people) do pc.face[k] = setmetatable({ is_local = k == i }, { __index = function(_, f) return W.people[k][f] end }) end
  local hod = { elements = { fire = 0x100 } }
  function hod.on(e, f, o) assert(({ stage_start = 1, input = 1, grabbed = 1, thrown = 1, throw_land = 1, grab_end = 1, death = 1, hit = 1, after_update = 1 })[e], e) for k in pairs(o and o.filter or {}) do assert(e == "death" and k == "kind") end pc.on[e] = pc.on[e] or {} table.insert(pc.on[e], f) end
  hod.net = {}
  function hod.net.on(n, f) assert(n == "blast") pc.heard = f end
  function hod.net.send(p, n, v) assert(p.is_local and n == "blast") if W.busy then return false end pc.sent = (pc.sent or 0) + 1 for _, o in ipairs(W.pcs) do o.heard(o.face[p.index], v) end return true end
  function hod.players() local t = {} for k in ipairs(W.people) do t[k] = pc.face[k] end return t end
  function hod.log(l, s) assert(l == "info" and s:sub(1, 8) == "things: ") pc.log[#pc.log + 1] = s end
  function hod.enemy_info(e) if e.candle then return nil end return { number = e.number, record = e.record, object = e.object, grabbable = e.alive and not e.by } end
  function hod.held(p) local g = W.grabs[p.index] if g then return g.e, g.state end end
  function hod.enemy_boxes(q) local t = {} for _, e in ipairs(W.foes) do if e.alive and math.abs(e.x - q.x) <= q.hw + 13 and math.abs(e.y - 18 - q.y) <= q.hh + 18 then t[#t + 1] = { enemy = e, d = math.abs(e.x - q.x) } end end table.sort(t, function(a, b) return a.d < b.d end) return t end
  if CANDLES then function hod.things(q) local t = {} for _, e in ipairs(W.candles) do if e.alive and math.abs(e.x - q.x) <= q.hw then t[#t + 1] = { thing = e, kind = "candle", grabbable = not e.by } end end return t end end
  function hod.pick_up_hint(p) assert(p.is_local) if W.chest then return "busy" end pc.hints = pc.hints + 1 return "shown" end
  function hod.grab(p, e, o) assert(p.is_local and o.time <= 30 and o.x == 0) if e.by or not e.alive then return false, "taken" end if W.slow then W.queued = e return true end e.by, e.owner = p.index, p.index W.grabs[p.index] = { e = e, state = "held", y = o.y } W.tell("grabbed", p.index, e) return true end
  function hod.throw(p, o) assert(p.is_local and o.through == false) local g = W.grabs[p.index] assert(g.state == "held") g.state, g.throw = "thrown", o W.tell("thrown", p.index, g.e) return true end
  function hod.release(p) assert(p.is_local) W.finish(p.index, "released") return true end
  function hod.break_thing(e) assert(e.object) pc.breaks = pc.breaks + 1 W.doomed = e return true end
  function hod.owns(e) return (e.owner or 1) == i end
  function hod.strike(o) assert(o.owner.is_local and o.owner.alive and o.power > 0 and o.key >= 0 and o.key <= 127 and o.hw == o.hh) pc.strikes[#pc.strikes + 1] = o return o end
  function hod.hurt_self(p, n, o) assert(p.is_local and n > 0) pc.hurts[#pc.hurts + 1] = { n, o.lethal } return true end
  pc.fire = function(e, ...) local r for _, f in ipairs(pc.on[e] or {}) do r = f(...) or r end return r end
  W.pcs[i] = pc
  assert(load(SCRIPT, "things", "t", setmetatable({ hod = hod }, { __index = _G })))()
  pc.fire("stage_start")
  return pc
end
function W.tell(ev, who, e, ...) for _, pc in ipairs(W.pcs) do pc.fire(ev, pc.face[who], e, ...) end end
function W.finish(who, why) local g = W.grabs[who] W.grabs[who] = nil g.e.by = nil W.tell("grab_end", who, g.e, why) end
function W.die(e) if not e.alive then return end e.alive = false for _, pc in ipairs(W.pcs) do pc.fire("death", e) end end
function W.frame() if W.doomed then local e = W.doomed W.doomed = nil W.die(e) end for _, pc in ipairs(W.pcs) do for k = 1, #W.people do pc.fire("after_update", pc.face[k]) end end end
function W.press(i, held, pressed) return W.pcs[i].fire("input", W.pcs[i].face[i], held | pressed, pressed) end
local USE, DOWN, ATTACK = 0x400, 0x8, 0x20

local a, b = person(1, 100), person(2, 400)
local barrel, table_, wolf = foe("DLL_BARREL", 130, 200), foe("DLL_TABLE", 700, 200), foe("DLL_BARREL", 108, 200, false)
local one, two = W.join(1), W.join(2)
W.frame()
"""
PLAY = r"""
assert(one.hints == 1 and two.hints == 0, "the hint is at the one who stands beside it")
assert(W.press(1, 0, 0x10) == nil and W.press(2, 0, USE) == nil and not W.grabs[1] and not W.grabs[2], "other buttons and places do nothing")
W.chest = true W.frame()
assert(W.press(1, 0, USE) == nil and not W.grabs[1], "a chest's hint: the button is the chest's")
W.chest = false W.frame()
assert(W.press(1, 0x800, USE) == nil and not W.grabs[1], "the item button is held: the use button confirms the item")
local r = W.press(1, 0, USE)
assert(W.grabs[1] and W.grabs[1].e == barrel and W.grabs[1].y == -40 and r.pressed & USE == 0, "picked up, over the head")
W.frame() local h = one.hints W.frame() assert(one.hints == h, "no hint with full hands")
r = W.press(1, 1, ATTACK) assert(r.buttons == 1 and r.pressed == 0, "no weapon, but it walks")
W.press(1, DOWN, USE) assert(not W.grabs[1] and barrel.alive, "put down, whole")
W.frame() W.press(1, 0, USE) W.finish(1, "time") assert(W.grabs[1] and W.grabs[1].e == barrel, "half a minute later it is still in the hands")
-- the game takes a lift up an update later: no hint in between, and it comes back when nothing came of it
for _ = 1, 30 do W.frame() end h = one.hints local g0 = W.grabs[1] W.grabs[1] = nil W.frame() assert(one.hints == h, "no hint before its end is told") W.grabs[1] = g0
W.slow = true W.finish(1, "time") assert(W.queued == barrel and not W.grabs[1]) W.frame() assert(one.hints == h, "no hint while it is lifted again")
W.queued = nil for _ = 1, 12 do W.frame() end assert(one.hints > h, "a lift nothing came of, and no word of its end: the hint is back")
W.press(1, 0, USE) h = one.hints W.frame() assert(W.queued == barrel and one.hints == h) W.tell("grab_end", 1, barrel, "taken") W.frame() assert(one.hints == h + 1, "refused: the hint is back at once")
W.slow = false W.press(1, 0, USE) assert(W.grabs[1] and W.grabs[1].e == barrel, "and it can be lifted")
W.finish(1, "hurt") assert(not W.grabs[1] and barrel.alive, "a blow: dropped, whole")
W.frame() W.press(1, 0, USE) W.press(1, 0, USE)
local g = W.grabs[1] assert(g.state == "thrown" and g.throw.vx > 0 and g.throw.vy < 0 and g.throw.target_damage == 20, "thrown the way it looks")
assert(W.press(1, 0, ATTACK) == nil, "the hands are free again")
move(a, 300) barrel.x = 380
W.finish(1, "hit") barrel.owner = 2 W.frame()   -- (another PC owns it by the time it breaks)
assert(not barrel.alive and one.breaks == 1 and two.breaks == 0, "it broke, asked for by the thrower's PC alone")
W.frame()
assert(#one.strikes == 1 and #two.strikes == 0, "one explosion hurts the enemies")
local s = one.strikes[1] assert(s.x == 380 and s.y == 182 and s.hw == 60 and s.power == 80 and s["repeat"] == 1, "where it was, as big as made")
assert(#one.hurts == 0 and #two.hurts == 1 and two.hurts[1][1] == 40 and two.hurts[1][2] == false, "each PC hurts its own player, if near")
W.frame() assert(#one.strikes == 1 and #two.hurts == 1, "once")
one.fire("hit", nil, wolf, 80, 0, s) one.fire("hit", nil, wolf, 9, 0, nil) one.fire("hit", nil, wolf, 9, 0, {})
local want = { [[things: 2 kinds in this level, picking up is on]], [[things: lifted #0 "Exploding barrel" at 130, 200 by player 1, frame 3]], [[things: put down #0 "Exploding barrel" at 130, 200 by player 1, frame]],
  [[things: dropped (time) #0]], [[things: dropped (hurt) #0]], [[things: thrown #0]], [[things: stopped (hit) #0]], [[things: broke (hit) #0 "Exploding barrel" at 380, 200, frame]], [[things: blast of #0 "Exploding barrel" at 380, 182, frame]],
  [[things: the blast of #0 "Exploding barrel" hurt enemy #2 by 80, frame]] }
local all = table.concat(one.log, "\n") for _, l in ipairs(want) do assert(all:find(l, 1, true), l .. " is not in the log:\n" .. all) end
assert(select(2, all:gsub("hurt enemy", "")) == 1 and table.concat(two.log, "\n"):find([[hurt player 2 by 40]], 1, true), "only what a blast did")
-- one lifted while another still flies: each ends as it should
do local x, y = foe("DLL_BARREL", 305, 200), foe("DLL_BARREL", 310, 200)
W.frame() W.press(1, 0, USE) local first = W.grabs[1].e W.press(1, 0, USE) local flew = W.grabs[1] W.grabs[1] = nil W.frame() W.press(1, 0, USE)
assert(W.grabs[1] and W.grabs[1].e ~= first, "the second is in the hands") first.by = nil W.tell("grab_end", 1, first, "landed") W.frame()
assert(not first.alive and W.grabs[1].e.alive, "the first broke, the second is held") W.press(1, DOWN, USE) W.grabs[1] = nil x.alive, y.alive = false, false one.strikes, one.hurts, two.hurts = { s }, {}, {} W.frame() one.strikes = { s } end
local c, d = foe("DLL_BARREL", 1000, 200), foe("DLL_BARREL", 1050, 200)
W.die(c) W.die(d) W.frame()
assert(#one.strikes == 3 and one.strikes[2].key ~= one.strikes[3].key, "two at once both count")
-- it dies of another's blow before it is asked to break: its thrower's PC strikes all the same
do local x = foe("DLL_BARREL", 305, 200) one.strikes, two.strikes = {}, {} W.frame() W.press(1, 0, USE) W.press(1, 0, USE)
local g = W.grabs[1].e assert(g == x) x.owner = 2 W.grabs[1] = nil W.die(x) one.log = {} end
W.frame() assert(#one.strikes == 0 and #two.strikes == 1, "shot down in the air: its owner's")
do local x = foe("DLL_BARREL", 305, 200) W.frame() W.press(1, 0, USE) W.press(1, 0, USE) x.owner = 2 W.finish(1, "hit") W.doomed = nil W.die(x) W.frame()
assert(#one.strikes == 1 and #two.strikes == 1, "just stopped: its thrower's") end
-- a mod's own throw, and a thrower who has left: the owner's
do local x = foe("DLL_BARREL", 900, 200) x.owner = 1 W.grabs[1] = { e = x, state = "thrown" } W.finish(1, "landed") W.die(x) W.frame() assert(#one.strikes == 2, "a mod's throw")
local y = foe("DLL_BARREL", 900, 200) y.owner = 1 W.tell("thrown", 2, y) for _, pc in ipairs({ one }) do pc.fire("grab_end", pc.face[2], y, "landed") end
for _ = 1, 130 do W.frame() end W.die(y) W.frame() assert(#one.strikes == 3, "its thrower is gone: after a while the owner's") end
one.strikes, two.strikes, one.hurts, two.hurts = { s, s, s }, {}, {}, {}
-- the one whose PC would strike is dead: a living player's strikes instead, once, and later when the link is busy
do local dead, x = W.people[1], foe("DLL_BARREL", 900, 200) dead.alive, W.busy, x.owner = false, true, 1 W.die(x) for _ = 1, 5 do W.frame() end
assert(#one.strikes == 3 and #two.strikes == 0 and not one.sent, "the link is busy: it waits") W.busy = false for _ = 1, 4 do W.frame() end
assert(one.sent == 1 and #one.strikes == 3 and #two.strikes == 1, "the other's PC strikes for it, once")
local s2 = two.strikes[1] assert(s2.x == 900 and s2.y == 182 and s2.hw == 60 and s2.power == 80 and #two.hurts == 0, "the same blast, and it hurts no player twice")
two.fire("hit", nil, wolf, 80, 0, s2) assert(table.concat(two.log, "\n"):find([[the blast of #]] .. x.number .. [[ "Exploding barrel" hurt enemy #2 by 80]], 1, true), "in the log")
local y = foe("DLL_BARREL", 900, 200) W.people[2].alive, y.owner = false, 1 W.die(y) for _ = 1, 3 do W.frame() end
assert(one.sent == 1 and #one.strikes == 3 and #two.strikes == 1, "nobody lives: nobody strikes") dead.alive, W.people[2].alive = true, true
for _, v in ipairs({ 5, { to = 2 }, { to = 2, x = 1, y = 1, record = "DLL_WOLF" }, { to = 2, x = 1, y = 1, record = "DLL_TABLE" }, { to = 2, x = "1", y = 1, record = "DLL_BARREL" }, { to = 2, x = 0/0, y = 1, record = "DLL_BARREL" }, { to = 2, x = 1, y = 1/0, record = "DLL_BARREL" } }) do two.heard(two.face[1], v) end
W.frame() assert(#two.strikes == 1, "what is no blast is left out") two.strikes = {} end
-- a table: thrown and landed it stays whole, and never explodes
move(b, 690) W.frame() W.press(2, 0, USE) assert(W.grabs[2] and W.grabs[2].e == table_) W.press(2, 0, USE) W.finish(2, "landed")
assert(table_.alive and two.breaks == 0, "a table that doesn't break")
W.die(table_) W.die(wolf) W.frame() assert(#two.strikes == 0 and #one.strikes == 3, "no explosion of a table, nor of an enemy")
print("PLAYED")
"""
GAMES = r"""
W.press(1, 0, USE) assert(W.grabs[1].e == barrel, "the maker's own comes first") W.press(1, DOWN, USE)
W.candles[1] = { x = 410, y = 200, alive = true, candle = true } for _ = 1, 7 do W.frame() end
assert(two.hints >= 1, "a candle has the hint too")
W.press(2, 0, USE) assert(W.grabs[2] and W.grabs[2].e == W.candles[1]) W.press(2, 0, USE)
assert(W.grabs[2].throw.target_damage == 15) W.finish(2, "landed")
assert(two.breaks == 0, "the game breaks its own things itself")
W.candles[1].by = nil W.frame()
-- a mod's own grab stays the mod's
two.face[2].index = 2 W.grabs[2] = { e = table_, state = "held" }
assert(W.press(2, 0, USE) == nil and W.grabs[2].state == "held", "not ours to throw")
print("PLAYED")
"""
OFF = r"""
assert(one.hints == 0 and W.press(1, 0, USE) == nil and not W.grabs[1], "nobody picks up anything")
move(b, 140) W.die(barrel) W.frame()
assert(#one.strikes == 1 and #one.hurts == 1 and #two.hurts == 1, "it explodes all the same")
print("PLAYED")
"""


def thing(**o):
    return dict(things.NEW, **o)


def scripts():
    print("---- the script of a start")
    blast = {"size": 60, "enemies": 80, "players": 40, "deadly": False}
    entries = [{"record": "DLL_BARREL", "name": "Exploding barrel", "box": [-13, -36, 13, 1], "object": thing(blast=blast)},
               {"record": "DLL_TABLE", "name": "Table\"]] os.exit()", "box": [-20, -20, 20, 1], "object": thing(breaks=False)}, {"record": "DLL_WOLF", "box": [-9, -9, 9, 1]},
               {"record": "x} os.exit() --", "object": thing(blast=blast)}, {"record": "DLL_BAD", "object": thing(hit="1) os.exit(")}]
    rows = things.rows(entries)
    ok("things only, none with odd names or numbers", sorted(rows) == ["DLL_BARREL", "DLL_TABLE"] and rows["DLL_TABLE"]["name"] == "Table os.exit" and rows["DLL_BARREL"]["mid"] == -18, rows)
    ok("no script without a need", things.script(False, {}) == "" == things.script(False, {"DLL_TABLE": rows["DLL_TABLE"]}) and things.script(True, {}) != "")
    with open(os.path.join(TOOLS, "hodlib", "hod_names.json"), encoding="utf-8") as f:
        names = json.load(f)["names"]
    import re
    used = sorted(set(re.findall(r"\bhod\.([a-z_]+)", things.script(True, rows))))
    ok("every call it makes is one of the game's", all(n in names for n in used), [n for n in used if n not in names])
    try:
        from test_nativemoves import lua_runner
        run = lua_runner()
    except Exception as e:  # noqa: BLE001  (no compiler here)
        run = print("no Lua host: %s" % e)
    if not run:
        print("skip  no Lua here to play the script")
        return
    with tempfile.TemporaryDirectory() as t:
        for what, on, play in (("picked up, thrown and broken", True, PLAY), ("with candles of the game", True, GAMES), ("in a level where nobody picks up things", False, OFF)):
            f = os.path.join(t, "play.lua")
            with open(f, "w", encoding="utf-8", newline="\n") as h:
                h.write("CANDLES = %s\nSCRIPT = %s\n" % ("true" if play is GAMES else "false", json.dumps(things.script(on, rows))) + MOCK + play)
            r = subprocess.run([run, f], capture_output=True, text=True, timeout=60)
            ok("played by two PCs: %s" % what, r.returncode == 0 and "PLAYED" in r.stdout, r.stdout + r.stderr)


def refused(what, fn, part):
    try:
        got = fn()
    except (enemylib.EnemyLibError, ownedit.OwnEditError, things.ThingError) as ex:
        return ok(what, part in str(ex), ex)
    ok(what, False, "not refused: %r" % (got,))


def library(tmp, content):
    print("---- from the Enemy Maker into an install")
    e = enemylib.new("own", "thing", content)
    ok("a new object is our barrel, saved nowhere yet", e["own"]["object"]["blast"]["size"] == 60 and e["own"]["object"]["break"] == 1 and e["hp"] == 1 and not e["bestiary"] and not os.path.isdir(enemylib.LIB))
    e = enemylib.save(e)
    ok("saved and read again", enemylib.load(e["id"])["own"] == e["own"] and e["own"]["touch"] is False)
    odd = copy.deepcopy(e)
    odd["points"], odd["bestiary"], odd["ai"] = 500, True, {"mode": "replace", "level": "lua", "lua": "x"}
    odd["own"].update(boss=True, touch=True, attack_box=True)
    odd["own"]["move"]["think"] = "ai"
    v = enemylib.validate(odd)
    ok("what makes an enemy goes", v["points"] == 0 and v["bestiary"] is False and "ai" not in v and v["own"] == e["own"], v)
    for what, change, part in (("too big an explosion", {"blast": {"size": 5000}}, "whole number"), ("half a number", {"hit": 1.5}, "whole number"), ("a number that is none", {"hit": float("nan")}, "whole number"),
                               ("no such animation", {"break": 7}, "none of its animations"), ("the picture it stands with", {"break": 0}, "one of their own"), ("a word", {"lift": "yes"}, "damaged")):
        bad = copy.deepcopy(e)
        bad["own"]["object"].update(change)
        refused("refused: " + what, lambda: enemylib.validate(bad), part)
    lv = base.level(e)
    ok("the level says it needs a game with things", things.used(lv) and sharepack._level_format(lv) == 22 <= version.LEVEL_FORMAT and sharepack.pack_version_of(lv) == 20 == version.SHARE_PACK_VERSION)
    ok("... also by its setting alone, and not without", things.used({things.KEY: True}) and not things.used({things.KEY: 1}) and sharepack._level_format({"format": 2}) < 22)
    lv = se.complete(lv)
    _, recipe = ce.placeholders(lv)
    dst, _ = base.package(tmp, recipe)
    ok("a built package has one", things.in_package(dst))
    p = base.pack(tmp, dst, **{things.KEY: True})
    info = chapterpack.read_manifest(p)
    ok("the chapter: its format and the setting", info["format"] == chapterpack.FORMAT_THINGS and things.on(info), info["format"])
    inst = chapterpack.install(p, os.path.join(tmp, "content2"), os.path.join(tmp, "headers2"), 40, 40)["folder"]
    entry, = se.read_file(inst)
    ok("installed: what the game reads", entry["object"]["lift"] is True and entry["death_anim"] == entry["anims"][1]["name"] and entry["anims"][1]["loop"] is False and entry["touch"] is False
       and entry["gravity"] is True and "script" not in entry and isinstance(entry["sounds"]["death"], int), entry)
    with open(os.path.join(inst, "mod.json"), encoding="utf-8") as f:
        mod = json.load(f)
    ok("... and the setting, in its fingerprint", things.on(mod) and levelsettings.package_settings(inst).get(things.KEY) is True)
    ok("the installed level has one", things.in_package(inst))
    u = mod["uuid"]
    pk = [{"kind": "mod", "folder": inst, "mod": mod, "title": "T"}]
    got = things.collect(pk, {u: 40})
    ok("a start writes its script", len(got) == 1 and got[0]["chapter"] == 40 and entry["record"].encode() in got[0]["lua"] and b"PICK_UP = true" in got[0]["lua"], got)
    ok("... beside the level's own", got[0]["id"] != levelscript.mod_id(u) and got[0]["id"].startswith(levelscript.MOD_PREFIX) and things.collect(pk, {}) == [])
    root = os.path.join(tmp, "features")
    value, left = levelscript.write(root, got, "a-mod", most=None)
    with open(os.path.join(root, "behaviour", got[0]["id"], "behaviour.txt"), encoding="utf-8") as f:
        ok("... as a script of its chapter", value == "a-mod," + got[0]["id"] and not left and "chapter 40\n" in f.read())
    has = toolcaps.has_feature
    try:
        toolcaps.has_feature = lambda name, exe=None: name != things.FEATURE
        ok("an older OpenHoD: the build says so", any("pick up things" in n for n in build_package.script_notes(lv)))
        toolcaps.has_feature = lambda name, exe=None: True
        ok("... and nothing on one that can", not build_package.script_notes(lv))
    finally:
        toolcaps.has_feature = has


def main():
    tmp = tempfile.mkdtemp(prefix="hod_things_")
    saved = enemylib.LIB, enemylib.ASSETS, enemylib.ROOT, ce.module_store, toolcaps.has_feature, toolcaps.is_openhod
    enemylib.ROOT, enemylib.LIB, enemylib.ASSETS = tmp, os.path.join(tmp, "projects", "enemies"), os.path.join(tmp, "projects", "assets")
    ce.module_store = lambda root=None: os.path.join(tmp, "store")
    toolcaps.has_feature = lambda name, exe=None: name in base.FEATURES | {things.FEATURE}
    toolcaps.is_openhod = lambda: True
    try:
        scripts()
        library(tmp, os.path.join(tmp, "content"))
    finally:
        enemylib.LIB, enemylib.ASSETS, enemylib.ROOT, ce.module_store, toolcaps.has_feature, toolcaps.is_openhod = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
