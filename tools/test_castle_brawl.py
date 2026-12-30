"""Castle Brawl (examples/build_castle_brawl_example.py), offline: its level and enemies are ones the tools take, a dog that is called
comes out of its tunnel (its script in the game's own script engine), and the level's script is played on two PCs of one online
game (a small stand-in for the game; the real one is C-editor-brawl-mockup).
  .venv/Scripts/python.exe -I tools/test_castle_brawl.py"""
import base64
import concurrent.futures
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "charhost")]
from hodlib import bossrooms, customenemies as ce, levelscript, scriptenemies as se, survivalarena  # noqa: E402

FAILS = []
LEVEL = os.path.join(os.path.dirname(HERE), "examples", "levels", "Castle Brawl Example.json")


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or detail == "" else "  -- %s" % (detail,)))
    ok or FAILS.append(what)


MOCK = r"""
local W = { pcs = {}, foes = {}, blocks = "whole", queue = {}, survival = false, people = {}, spawned = 0, time = 0 }
local function copy(v) if type(v) ~= "table" then return v end local t = {} for k, x in pairs(v) do t[k] = copy(x) end return t end
local function person(i, x, y)
  local p = { index = i, x = x, y = y - 20, feet_x = x, feet_y = y, hp = 100, hp_max = 100, alive = true }
  W.people[i] = p
  return p
end
local function box(p) p.box_left, p.box_right, p.box_top, p.box_bottom, p.y = p.x - 8, p.x + 8, p.feet_y - 40, p.feet_y, p.feet_y - 20 end
function W.join(i, host, x, y)
  local real = person(i, x, y) box(real)
  local pc = { i = i, host = host, on = {}, net = {}, timers = {}, clears = 0, strikes = 0, hurts = {}, texts = {}, world = 0, row = {}, anchors = {}, faces = {}, real = real }
  local function face(k)
    pc.faces[k] = pc.faces[k] or setmetatable({ is_local = k == i }, { __index = function(_, f) return W.people[k][f] end })
    return pc.faces[k]
  end
  pc.face = face
  local hod = { net = {}, overlay = {} }
  function hod.players() local t = {} for k, p in pairs(W.people) do if p.alive or not W.hide_dead then t[#t + 1] = face(k) end end table.sort(t, function(a, b) return a.index > b.index end) return t end
  function hod.is_host() return pc.host end
  function hod.log(level, ...) assert(level == "info" and pc.host) end
  function hod.rand() return 0.25 end
  local FILTERS = { death = "kind" }                                   -- (the ones the game knows for the events used here: bh_api.h filter_key_ok)
  function hod.on(e, f, o)
    assert(({ after_update = 1, frame = 1, hurt = 1, hit = 1, death = 1 })[e], e)
    for k in pairs(o and o.filter or {}) do assert(FILTERS[e] == k, e .. ": filter key " .. k) end
    pc.on[e] = pc.on[e] or {} table.insert(pc.on[e], f)
  end
  function hod.every(s, f) pc.timers[#pc.timers + 1] = { s, s, f } end
  function hod.net.on(n, f) pc.net[n] = f end
  function hod.net.send(p, n, v) assert(p.is_local and pc.inside, "sent from outside the player's own update") W.queue[#W.queue + 1] = { i, n, copy(v) } return true end
  function hod.spawn_enemy(kind, x, y, o)
    if not pc.host then return nil, "online: only the host spawns" end
    assert(#kind == 36 and (o.facing == 1 or o.facing == -1)) W.spawned = W.spawned + 1
    W.foes[#W.foes + 1] = setmetatable({ x = x, y = y + 1, alive = true }, { __index = function(_, f) assert(f ~= "on_floor", "not there for a script enemy") end }) return #W.foes
  end
  function hod.spawned(t) local e = W.foes[t] return e and e.alive and e or false end
  function hod.actors() return W.foes end
  function hod.skeletons_go_on() assert(pc.inside) return not W.survival end
  function hod.end_survival(t)
    assert(pc.host and W.survival)
    if W.ended then return nil, "the round is ending already" end
    W.ended = copy(t) W.ended_at = W.time return true
  end
  function hod.clear_stage() pc.clears = pc.clears + 1 return not W.survival end
  function hod.copy_blocks(...) assert(pc.host) assert(select("#", ...) == 6) W.blocks = ... W.copies = (W.copies or 0) + 1 end
  function hod.restore_blocks() assert(pc.host) W.blocks = "whole" end
  function hod.strike(o) assert(o.owner.is_local and o.power > 0 and o.key < 128) pc.strikes = pc.strikes + 1 end
  function hod.hurt_self(p, n) assert(p.is_local) pc.hurts[#pc.hurts + 1] = n pc.hurting = n return true end      -- (it comes after the update)
  function hod.heal(p, n) assert(p.is_local) pc.heals = (pc.heals or 0) + 1 pc.healing = 3 return true end      -- (it comes some frames later)
  function hod.damage_rule(o) assert(o.cancel and o.seconds) return {} end
  function hod.anchor(p, x, y, s) assert(p.is_local and s > 0) pc.anchors[#pc.anchors + 1] = { x, y } real.x, real.feet_y = x, y + 20 box(real) return true end
  function hod.overlay.ready() return true end
  function hod.overlay.text(x, y, s) assert(#s <= 128 and x > -1 and x < 1280 and y < 720, s) pc.texts[s] = true pc.who = s:match("^P(%d)$") and s:match("%d") + 31 or nil return true end
  function hod.overlay.text_width(s, o) return #s * 6 * o.size end
  function hod.overlay.quads(q, o)
    assert(#q % 4 == 0) for _, v in ipairs(q) do assert(#v == 3 and v[1] == v[1]) end
    if o.space == "world" then pc.world = pc.world + 1 pc.coin_x = q[1][1] end
    if o.space == "screen" and q[1][3] == 0xFFFFE28C and q[1][2] > 600 and pc.who then pc.row[pc.who] = (pc.row[pc.who] or 0) + 1 end
    return true
  end
  local env = setmetatable({ hod = hod }, { __index = _G })
  assert(load(SCRIPT, "=castle_brawl", "t", env))()
  W.pcs[#W.pcs + 1] = pc
  return pc
end
function W.fire(pc, e, ...) local r for _, f in ipairs(pc.on[e] or {}) do r = f(...) or r end return r end
function W.run(s)
  for _ = 1, math.floor(s * 60 + 0.5) do
    W.time = W.time + 1 / 60
    local q = W.queue W.queue = {}
    for _, m in ipairs(q) do for _, pc in ipairs(W.pcs) do pc.net[m[2]](pc.face(m[1]), copy(m[3])) end end
    for _, pc in ipairs(W.pcs) do
      if pc.healing then pc.healing = pc.healing - 1 if pc.healing == 0 then pc.real.hp, pc.healing = 100, nil end end
      for _, t in ipairs(pc.timers) do t[1] = t[1] - 1 / 60 if t[1] <= 1e-6 then t[1] = t[1] + t[2] t[3]() end end
      pc.inside = true W.fire(pc, "after_update", pc.face(pc.i), 1 / 60) pc.inside = false
      if pc.hurting then pc.real.hp, pc.hurting = math.max(1, pc.real.hp - pc.hurting), nil end
      pc.world, pc.row, pc.who = 0, {}, nil W.fire(pc, "frame", nil, 1 / 60)
    end
  end
end
function W.kill(e, x, y) e.x, e.y, e.alive = x or e.x, y or e.y, false for _, pc in ipairs(W.pcs) do W.fire(pc, "death", e) end end
function W.standing() local n = 0 for _, e in ipairs(W.foes) do for _, y in ipairs({ 496, 560, 624, 688 }) do if e.alive and math.abs(e.y - y) <= 4 then n = n + 1 end end end return n end
function W.at(pc, x, feet) pc.real.x, pc.real.feet_y = x, feet box(pc.real) end
function W.eq(a, b, what) if a ~= b then error(what .. ": " .. tostring(a) .. ", wanted " .. tostring(b), 2) end end
-- What a PC shows: whether a coin lies in the hall, and how many a player has
function W.lying(pc) for _ = 1, 20 do W.run(1 / 60) if pc.world > 0 then return true end end return false end
function W.score(pc, i) W.run(1 / 60) return pc.row[i] or 0 end
function W.text(pc, s) for t in pairs(pc.texts) do if t:find(s, 1, true) then return true end end return false end
"""
# (the hall's left edge is x 768, its ground y 688, the low shelves 624, the middle one 560)
BRAWL = r"""
local a, b = W.join(32, true, 864, 687), W.join(33, false, 1056, 687)      -- (an online room counts from 32)
W.survival = SURVIVAL
local function home() W.at(a, 864, 687) W.at(b, 1056, 687) end
local function foe()
  for _ = 1, 40 do for _, f in ipairs(W.foes) do if f.alive then return f end end W.run(0.5) end
  error("no dog comes")
end
local function take(pc, n) for _ = 1, n or 1 do W.kill(foe(), 1000, 540) W.run(1) W.at(pc, 1000, 559) W.run(0.5) home() W.run(0.2) end end
local function hit_a()                   -- a blow of b's, as the game reports it
  W.fire(a, "hurt", a.face(32), b.face(33), 25, 0, 0, b.face(33))
  if SURVIVAL then W.fire(a, "hit", b.face(33), a.face(32), 25, 0) end
end
-- the dogs come
W.run(3.5) W.eq(W.spawned, 0, "no dog while the stage opens")
W.run(1) W.eq(W.spawned, 1, "the first dog")
W.run(20) W.eq(W.spawned, 2, "two at first")
W.run(120) W.eq(W.spawned, 5, "five at most")
-- one coin, two hands at once: one of them has it
W.at(a, 960, 559) W.at(b, 966, 559) W.kill(foe(), 963, 540) W.run(2) home() W.run(1)
local pa, pb = W.score(a, 32), W.score(a, 33)
W.eq(pa + pb, 1, "one of the two has it") W.eq(W.score(b, 32) == pa and W.score(b, 33) == pb, true, "both PCs say who")
-- one that nobody takes
W.kill(foe(), 900, 540) W.run(7) W.eq(W.lying(b), true, "a coin lies there for a while")
W.run(2) W.eq(W.lying(a) or W.lying(b), false, "then it is gone")
-- a hit makes a player lose one
while W.score(a, 32) < 2 do take(a) end
hit_a() W.run(0.2) W.eq(#a.hurts, SURVIVAL and 0 or 1, "a blow of another player") W.eq(W.score(b, 32), 1, "costs a coin")
W.eq(W.lying(a) and W.lying(b), true, "it flies out") local x = a.coin_x W.run(0.6) W.eq(a.coin_x ~= x, true, "sideways")
hit_a() W.run(0.1) hit_a() W.run(0.1) W.eq(W.score(b, 32), 0, "the next blow takes the last one") W.eq(#a.hurts, SURVIVAL and 0 or 2, "not two at once")
W.run(10) W.eq(W.lying(a), false, "nobody took them") a.real.hp = 100
W.eq(W.fire(a, "hurt", a.face(32), W.foes[2], 900, 0, 0, nil).amount, 20, "a dog's touch") a.real.hp = 15
W.eq(W.fire(a, "hurt", a.face(32), W.foes[2], 900, 0, 0, nil).amount, 20, "and may kill") a.real.hp = 100
W.eq(W.fire(a, "hurt", a.face(33), W.foes[2], 900, 0, 0, nil), nil, "each PC for its own player")
-- the block
local function jump() W.at(b, 968, 687) W.run(0.1) for feet = 684, 656, -2 do W.at(b, 968, feet) W.run(1 / 60) end W.run(1) end
local up = foe() up.x, up.y = 900, 530      -- (in the air: it is not to be struck)
jump() W.eq(a.strikes, 0, "not the other PC") W.eq(b.strikes, W.standing(), "who hit it topples the dogs that stand, no other") W.eq(W.blocks ~= "whole", true, "the block is damaged") W.eq(W.copies, 1, "one jump is one blow")
local s1 = b.strikes W.run(1) W.eq(b.strikes, s1, "once a blow")
jump() jump() local s3 = b.strikes W.eq(s3 > s1, true, "three blows") jump() W.eq(b.strikes, s3, "then it is gone") home()
-- the way round
W.at(a, 758, 623) W.run(1 / 60) W.eq(a.real.x, 1152, "out on the left, in on the right")
W.at(a, 1162, 623) W.run(1 / 60) W.eq(a.real.x, 768, "and back") home()
-- knocked out
take(a) local had = W.score(b, 32) a.heals = 0
a.real.hp = 1 W.run(0.3) W.eq(a.heals, 1, "knocked out once") W.eq(W.score(b, 32), had - 1, "for one coin") W.eq(a.real.hp, 100, "knocked out: full HP again") W.eq(a.real.feet_y, 623, "at a start, on its floor")
if not SURVIVAL then
  while W.score(a, 32) < 2 do take(a) end had = W.score(b, 32) a.heals, a.real.hp = 0, 10 hit_a() W.run(0.5)
  W.eq(a.heals, 1, "knocked out by a player's blow") W.eq(W.score(b, 32), had - 1, "that is one coin too, not two")
end
-- a dog's touch, as the game reports it: it costs nothing, a death by it one coin, a death by a player's blow one coin
while W.score(a, 32) < 2 do take(a) end W.run(1) had = W.score(b, 32)
local function touch(hp) W.fire(a, "hurt", a.face(32), W.foes[1], 9, 0, 0, nil) a.real.hp, a.real.alive = hp, hp > 0 W.fire(a, "hit", W.foes[1], a.face(32), 9, 0) end
touch(50) W.run(0.2) W.eq(W.score(b, 32), had, "a dog's touch costs no coin") touch(0) W.run(2) W.eq(W.score(b, 32), had - 1, "killed by a dog: one coin")
W.at(a, 1130, 687) a.real.hp, a.real.alive = 100, true W.run(10) had = W.score(b, 32) touch(1) W.run(0.2) W.eq(W.score(b, 32), had - 1, "one HP left by a dog: knocked out, one coin")
a.real.hp = 100 W.run(10) while W.score(a, 32) < 2 do take(a) end W.run(1) had = W.score(b, 32)
W.fire(a, "hurt", a.face(32), b.face(33), 25, 0, 0, b.face(33)) W.fire(a, "hit", b.face(33), a.face(32), 25, 0) W.run(0.1) a.real.hp, a.real.alive = 0, false W.run(2)
W.eq(W.score(b, 32), had - 1, "killed by a player's blow: one coin") home() a.real.hp, a.real.alive = 100, true W.run(10)
-- the end: all five in one hand
home() W.run(10) W.eq(a.clears + b.clears, 0, "nobody has won")
if W.score(a, 32) == 0 then take(a) end take(b, 5 - W.score(a, 33) - W.score(a, 32)) W.run(1)
W.eq(W.score(a, 32) + W.score(a, 33), 5, "five in all, the lost ones came back") W.eq(a.clears + b.clears, 0, "all held, but not by one: it goes on")
while W.score(a, 32) > 0 do hit_a() W.run(1) end W.run(10) take(b, 5 - W.score(a, 33)) W.run(1) W.eq(W.score(a, 33), 5, "all five in one hand")
W.eq(a.clears == (SURVIVAL and 0 or 1) and b.clears == a.clears, true, "the end, on both PCs")
W.eq(W.text(a, SURVIVAL and "PLAYER 2 WINS!" or "PLAYER 2 WINS! Open the chest") and W.text(b, "PLAYER 2 WINS"), true, "it is said")
local n = W.spawned
if not SURVIVAL then W.kill(foe(), 900, 540) W.run(6) W.eq(W.spawned, n, "no dogs after the end") W.eq(W.lying(a), false, "and no sixth coin")
else
  W.eq(W.text(a, "chest"), false, "Survival has no chest") W.run(3) W.eq(W.ended and W.ended[33], 5, "the game ends the round, by the coins") W.eq(W.ended[32], 0, "each with his own")
end
print("PLAYED")
"""


# The round's own clock: after three minutes who has most wins, and nobody leads: a draw, and once more. Skeletons fight on.
LATE = r"""
local a, b = W.join(32, true, 864, 687), W.join(33, false, 1056, 687)
W.survival = SURVIVAL
local function foe() for _ = 1, 40 do for _, f in ipairs(W.foes) do if f.alive then return f end end W.run(0.5) end error("no dog") end
local function take(pc) W.kill(foe(), 1000, 540) W.run(1) W.at(pc, 1000, 559) W.run(0.5) W.at(a, 864, 687) W.at(b, 1056, 687) W.run(0.2) end
take(a) take(b) W.run(188 - 20) W.eq(W.text(b, "A DRAW"), false, "not yet") W.run(16) W.eq(W.text(b, "A DRAW"), true, "three minutes, one coin each: a draw") W.run(6)
-- a dog kills one of two, then both: skeletons, each death costs a coin
take(b) a.real.hp = 15 W.eq(W.fire(b, "hurt", b.face(33), W.foes[1], 9, 0, 0, nil).amount, 20, "a dog may kill one of two") b.real.alive = false W.run(0.5)
W.eq(W.score(a, 33), 0, "dead: a coin poorer") b.real.alive, b.real.hp = true, 100 W.run(12) local h = W.score(a, 33) take(b) take(b) W.eq(W.score(a, 33), h + 2, "it fights on")
a.real.hp = 15 W.eq(W.fire(a, "hurt", a.face(32), W.foes[1], 9, 0, 0, nil).amount, 20, "the last human may be killed too")
W.hide_dead = true a.real.alive = false b.real.alive = false W.run(3) W.eq(W.score(b, 33), h + 1, "a skeleton's death costs one coin, and a dead host still tells it")
W.eq(W.text(b, "P2"), true, "the dead stay in the table") a.real.alive, b.real.alive, a.real.hp, W.hide_dead = true, true, 100, false W.run(12)
take(b) W.eq(W.score(a, 33) >= 1, true, "a skeleton takes coins") W.run(175) W.eq(a.clears == 1 and b.clears == 1, true, "time is up: who leads wins") W.eq(W.text(a, "PLAYER 2 WINS"), true, "the skeleton")
print("PLAYED")
"""


# Survival: the round is over before the game's own 180 s, by the coins, though the winner and the host are dead and out of the game's list; equal, or none: a draw.
TIMEUP = r"""
W.survival, W.hide_dead = true, true
local a, b = W.join(32, true, 864, 687), W.join(33, false, 1056, 687)
local function foe() for _ = 1, 40 do for _, f in ipairs(W.foes) do if f.alive then return f end end W.run(0.5) end error("no dog") end
local function take(pc) W.kill(foe(), 1000, 540) W.run(1) W.at(pc, 1000, 559) W.run(0.5) W.at(a, 864, 687) W.at(b, 1056, 687) W.run(0.2) end
if COINS then take(a) take(b) take(b) take(b) end W.run(172 - W.time) W.eq(W.ended, nil, "not yet")
if COINS then a.real.alive = false b.real.alive = false end W.run(7)
W.eq(W.ended ~= nil and W.ended_at < 179, true, "the round is over in time") W.eq(W.ended[33], COINS and 2 or nil, "the dead one's points, one coin poorer") W.eq(W.ended[32], COINS and 0 or nil, "the host's")
W.eq(W.text(b, COINS and "PLAYER 2 WINS!" or "A DRAW!"), true, "it is said") W.eq(W.text(b, "Once more"), false, "once") W.eq(a.clears, 0, "no chest")
print("PLAYED")
"""


# Three players, and two of them leave: one with a coin, then the host in the middle of a draw.
LEAVE = r"""
local a, b, c = W.join(32, true, 864, 687), W.join(33, false, 1056, 687), W.join(34, false, 1100, 687)
local function foe() for _ = 1, 40 do for _, f in ipairs(W.foes) do if f.alive then return f end end W.run(0.5) end error("no dog") end
local function take(pc) local x = pc.real.x W.kill(foe(), 1000, 540) W.run(1) W.at(pc, 1000, 559) W.run(0.5) W.at(pc, x, 687) W.run(0.2) end
local function leave(pc) W.people[pc.i] = nil for i, q in ipairs(W.pcs) do if q == pc then table.remove(W.pcs, i) break end end end
take(b) take(c) W.eq(W.score(a, 34), 1, "the third player has one")
leave(c) W.run(11)
for _ = 1, 4 do take(a) end W.eq(W.score(a, 32), 4, "the coin of who left went back to the dogs") W.eq(a.clears, 0, "it goes on")
for _ = 1, 3 do W.fire(a, "hurt", a.face(32), b.face(33), 25, 0, 0, b.face(33)) W.run(1) end W.run(10) W.eq(W.score(a, 32), 1, "one each")
W.run(190) W.eq(W.text(b, "A DRAW"), true, "a draw")
leave(a) b.host = true W.run(12) b.texts = {} W.run(1) W.eq(W.text(b, "A DRAW"), false, "the new host begins the next round")
W.eq(W.score(b, 32), 0, "from nothing") take(b) W.eq(W.score(b, 32), 1, "and it is played (who is left is P1 now)")
print("PLAYED")
"""


def script_runner():
    """hodlib/enemyrun.py with the engine's program for enemy scripts as it is there, nothing built: this checkout's, or the main checkout's (a worktree has none
    of its own). None: neither."""
    import worktree_data
    from hodlib import enemyrun
    top = worktree_data.main_checkout()
    for tools in [HERE] + ([os.path.join(top, "tools")] if top else []):
        exe = os.path.join(tools, "bin", "enemyrun", "hodenemy_run.exe")
        if os.path.isfile(exe):
            enemyrun.exe = lambda *_a, **_k: exe
            return enemyrun
    return None


def dogs_come_out(p):
    """A called dog is out of its tunnel within 5 s, on the top shelf. Its own script in the game's script engine, in the level's cells, with the game's steps
    (hodlib/enemyai.py SimHost, hodlib/aiscenarios.py). Added here, because the game does it to every enemy that is called: at its first update it stands on the
    floor below it, looked for 16 px at a time (0x82240CB0). And hod.spawn_enemy may turn it the other way (it did on 26 December): so it is tried both ways."""
    er = script_runner()
    if not er:
        return print("skip  no script runner here (tools/bin/enemyrun): whether a called dog comes out of its tunnel")
    from hodlib import aiscenarios, enemyai
    from hodlib.scratch import walker
    own, lua = (p["custom_enemies"][0]["own"]["def"][k] for k in ("own", "lua"))
    raw, w = base64.b64decode(p["hit"]), p["width"]                     # (two bytes a cell: its collision, its room)
    cells = [list(raw[i:i + 2 * w:2]) for i in range(0, len(raw), 2 * w)]
    grid, view = aiscenarios.Grid(cells), 16 * min(i % w for i, r in enumerate(raw[1::2]) if r == 2)
    (l, t, r, b), (px, py) = own["frames"][0]["boxes"][0], own["frames"][0]["pivot"]
    box = walker.box_from_hitbox((l - px, t - py, r - px, b - py), half=own["move"]["half"])

    class Dog(enemyai.SimHost):
        def __init__(self, x, y, way):
            down = next(d for d in range(0, 101, 16) if grid.cell(x, y + d) & 3)
            super().__init__(x=x, y=y + down + 1 + grid.floor_q(x, y + down), room={"cells": cells, "player": {"floor": 0}}, box=box, face=way)
            self.home = (x, y)

        def ext(self, i, a):
            return view - self.x if enemyai.EXT_NAMES.get(int(i)) == "room_left" else super().ext(i, a)

    holes = [tuple(map(int, q)) for q in re.findall(r"\{ (\d+), (\d+), (-?1) \}", p["level_script"].split("local HOLES = ")[1].split("\n")[0])]
    inside = []
    with er.Session(er.Script(lua, "bone_dog", anims=[a["name"] for a in own["anims"]])) as s:
        for n, (x, y, inwards, way) in enumerate([(*h, way) for h in holes for way in (1, -1)]):
            dog, end = Dog(x, y, way), ""
            for _ in range(5 * enemyai.FPS):
                end = s.step(dog, n + 1)
                dog.physics()
                if end == "DEAD" or (dog.x - x) * inwards > 14:            # (14 px on, the darkness in front of the tunnel ends)
                    break
            if end == "DEAD" or (dog.x - x) * inwards <= 14 or abs(dog.y - y) > 4 or not dog.pic.get("shown", 1):
                inside.append("called at %d, %d and turned %s: %s at %d, %d %s" % (x, y, "right" if way > 0 else "left", s.state, dog.x, dog.y, s.log[:2] if end == "DEAD" else ""))
    x, y, inwards = holes[0]
    with er.Session(er.Script(lua, "bone_dog", anims=[a["name"] for a in own["anims"]])) as s:      # (one that goes round: down to the ground, into the tunnel, out at home)
        dog, seen, lap = Dog(x, y, inwards), [], ""
        for _ in range(90 * enemyai.FPS):
            end = s.step(dog, 1)
            dog.physics()
            if end == "DEAD":
                break
            if not seen or seen[-1] != s.state:
                seen.append(s.state)
            if "tunnel" in seen and s.state == "walk" and dog.pic.get("shown", 1) and (dog.x - x) * inwards > 14:
                lap = "home" if abs(dog.y - y) <= 4 else "at %d, %d" % (dog.x, dog.y)
                break
    check(lap == "home", "it goes round: through the hall, into a tunnel on the ground, and out at home again", (lap, seen, s.log[:2]))
    late = [q for body in re.findall(r"me:wait\([^)]*\)\n(.*?)\nend", lua, re.S) for q in body.split("\n") if not re.match(r"\s*(me\.\w+ = .*|return .*)$", q)]
    check(lua.count("me:wait(") == 3 and not late, "after a wait its script only sets values (online a PC that hears of the next state first skips the rest)", late)
    check(len(holes) == 2 and not inside, "a called dog comes out of its tunnel, whichever way the game turns it", inside or holes)


def runs_in_the_engine(p):
    """The level's script in OpenHoD's real script engine (hodlib/modtest.py): it loads, and play, blows, the way round and a knock-out bring no error. The
    small stand-in above once let a wrong filter through that the game refuses."""
    import worktree_data
    from hodlib import modtest
    top = worktree_data.main_checkout()
    exe = next((x for x in [modtest.RUNNER2] + ([os.path.join(top, "tools", "bin", "hodmodtest", "hodmod_test2.exe")] if top else []) if os.path.isfile(x)), None)
    if not exe:
        return print("skip  no engine runner here (tools/bin/hodmodtest/hodmod_test2.exe): the script in the real engine")
    who = {"hp": 100, "hp_max": 100, "is_local": True, "alive": True, "x": 960, "y": 668, "feet_x": 960, "feet_y": 687, "box_left": 952, "box_right": 968, "box_top": 648, "box_bottom": 687}
    quiet = {"no_log": ["error"]}
    steps = [{"event": "update", "repeat": 300, "expect": quiet}, {"event": "hurt", "amount": 25, "elements": 1}, {"event": "update", "repeat": 60},
             {"event": "hurt", "of": 2, "by": 1, "amount": 25, "elements": 1}, {"event": "hit", "of": 1, "hp_lost": 5}, {"event": "update", "repeat": 600, "expect": quiet},
             {"event": "update", "fields": {"x": 755, "box_left": 747, "box_right": 763}, "repeat": 3}, {"event": "update", "fields": {"hp": 5}, "repeat": 10, "expect": quiet}]
    with tempfile.TemporaryDirectory() as t:
        for name, text in (("files/main.lua", p["level_script"]), ("tests/load.json", json.dumps({"name": "loads and runs", "fields": who, "stage_start": True, "steps": steps})),
                           ("hodmod.json", json.dumps({"format": "hodmod", "format_version": 2, "uuid": "6f1d3b58-2c74-4e9a-b0d5-1226e8a30077", "id": "brawl-load", "version": 1, "title": "Brawl load",
                                                       "summary": "t", "author": "t", "scripts": [{"id": "main", "lua": "files/main.lua"}], "needs_features": ["spawn-enemy"]}))):
            os.makedirs(os.path.dirname(os.path.join(t, name)), exist_ok=True)
            with open(os.path.join(t, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        said = io.StringIO()
        try:
            rc = modtest.run(t, verbose=True, out=said, exe=exe)
        except modtest.TestError as e:
            rc = "%s" % e
    check(rc == (1, 0), "the level's script runs in the real script engine", (rc, said.getvalue()[-900:]))


def main():
    with open(LEVEL, encoding="utf-8") as f:
        p = json.load(f)
    q, recipe = ce.placeholders(p)
    check([e["name"] for e in recipe["enemies"]] == ["Coffin Hound", "Castle Brawl's camera"], "its enemies go into a chapter", [e.get("name") for e in recipe["enemies"]])
    check(not any(x.startswith("DLL_") for x in levelscript.spawn_kinds(p["level_script"])[0]) and p["tilesets"] == ["stage00_00"], "no official DLC")
    from hodlib import identity
    check(levelscript.spawn_kinds(p["level_script"]) == ([str(identity.migrate_level_enemy(p["uuid"], p["custom_enemies"][0]["id"]))], []), "the script calls the dog by its UUID")
    for e in p["custom_enemies"]:
        for pic in se.pictures(e["own"]["def"]):
            check(os.path.isfile(os.path.join(os.path.dirname(LEVEL), "assets", pic)), "its picture %s" % pic)
    br = bossrooms.clean_entries(p["boss_rooms"])
    k = p["normal"]["enemies"][0]
    check(len(br) == 1 and br[0]["camera"] and br[0]["bind"] == [{"x": k["x"], "y": k["y"], "name": "*"}], "the camera's room holds its keeper", br)
    check(survivalarena.has_layer(p) and survivalarena.layer_problems(p, lambda n: False) == [], "a Survival layout, nothing wrong with it", survivalarena.layer_problems(p, lambda n: False))
    check(p.get("skeletons_go_on") is True and p["format"] == 19, "skeletons fight on, so an older OpenHoD refuses the level", p["format"])
    check(p["level_script"].isascii() and p["custom_enemies"][0]["own"]["def"]["lua"].isascii(), "its scripts in plain letters")
    dogs_come_out(p)
    runs_in_the_engine(p)
    run = os.path.join(tempfile.gettempdir(), "hod_native_lua", "lua_run.exe")   # (the bare Lua host, built once)
    if not os.path.isfile(run):
        try:
            from test_nativemoves import lua_runner
            run = lua_runner()
        except Exception as e:  # noqa: BLE001  (no compiler here)
            run = print("no Lua host: %s" % e)
    if not run:
        print("skip  no Lua here to play the script")
    script = p["level_script"]
    endless = script.replace("local ROUND = 180 ", "local ROUND = 1e6 ")
    check(endless != script, "the round's length is where this test looks for it")
    plays = (("Co-op", endless, "SURVIVAL = false" + BRAWL), ("Survival", endless, "SURVIVAL = true" + BRAWL), ("Co-op, to the end of the time, with skeletons", script, "SURVIVAL = false" + LATE),
             ("Co-op, with two who leave", script, LEAVE), ("Survival, to the end of the time, both dead", script, "COINS = true" + TIMEUP), ("Survival, nobody has a coin", script, "COINS = false" + TIMEUP))

    def played(n):
        _what, lua, play = plays[n]
        f = os.path.join(t, "play%d.lua" % n)
        with open(f, "w", encoding="utf-8", newline="\n") as h:
            h.write("SCRIPT = %s\n" % json.dumps(lua) + MOCK + play)
        return subprocess.run([run, f], capture_output=True, text=True, timeout=120)
    if run:
        with tempfile.TemporaryDirectory() as t, concurrent.futures.ThreadPoolExecutor(2) as pool:
            for (what, _lua, _play), r in zip(plays, pool.map(played, range(len(plays)))):
                check(r.returncode == 0 and "PLAYED" in r.stdout, "played by two PCs in %s" % what, (r.stdout + r.stderr)[-600:])
    print("all ok" if not FAILS else "%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
