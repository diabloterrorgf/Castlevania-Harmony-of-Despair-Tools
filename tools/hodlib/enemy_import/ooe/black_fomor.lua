-- His dark flame: a long band that lies where its head has just been, so it bends along its way. Only its head hurts
-- It darts out, all but stops, looks where you are now, and comes for that place in a fast curve: be somewhere else then.
local PIECES = 40                                    -- its band, piece by piece (the last one is the head: the game draws a later part over an earlier one)
local BAND = 60                                      -- ticks: how long ago its head was where the band ends
local HALF_PIECE = 6                                 -- pixels: half as long as a piece's picture is
local STEEPER = 360 / 4096                           -- degrees a tick, more each tick: how it learns to turn
local TURNS_MOST = 7.53                              -- degrees a tick
local SEES_TO = 0.35                                 -- degrees: it doesn't see your place finer than that
local LOOKS_AT = 44                                  -- the tick in which it is slow enough to look for you again
local CREEPS, RUNS = FLAME_SPEED * 0.1652, FLAME_TOP * 1.0747                   -- pixels a second: how slow it is then, and how fast it gets in the end (measured)
enemy.values.burns, enemy.values.lit = false, 0      -- whether a flame is out, and how long it was when this state began
enemy.values.from_x, enemy.values.from_y, enemy.values.side = 0, 0, 1           -- (all places from his home: the same on every PC)
enemy.values.first_x, enemy.values.first_y, enemy.values.then_x, enemy.values.then_y = 0, 0, 0, 0

local function eighth(v) return math.floor(v * 8 + 0.5) / 8 end                 -- (a place every PC gets told exactly)

local function you(me)                               -- where your feet are, from his home
  return eighth(me:dx("player") - me:dx("home")), eighth(feet(me) - me:dy("home"))
end

local function fine(v) return math.floor(v * 4096 + 0.5) / 4096 end              -- (no PC reckons the last digits as another does)

local function goes(tick)                            -- how fast it is after so many ticks: it brakes until it all but stands and looks for you, then it hurries
  local since = tick - LOOKS_AT
  if since <= 0 then return FLAME_SPEED * FLAME_BRAKES ^ tick end
  return math.min(RUNS, CREEPS * FLAME_HURRIES ^ since)
end

local function bends(tick)                           -- how far it can turn in that tick: more and more, nearly from nothing again once it has looked; at its most it tires
  local learnt = STEEPER * (tick < LOOKS_AT and tick or tick - LOOKS_AT + 3.69)
  return learnt <= TURNS_MOST and learnt or TURNS_MOST * FLAME_STEADIES ^ ((learnt - TURNS_MOST) / STEEPER)
end

local function sees(x, y)                            -- which way your place lies for it: a hair too level, or too upright where it dives. So once it is past you it always falls off to the same side: down, when it came down at you at a flat slant
  local way = math.deg(math.atan(y, x))
  local straight = math.floor(way / 90 + 0.5) * 90
  local beside = way - straight
  local seen = math.floor(math.abs(beside) / SEES_TO) * SEES_TO
  return straight + (beside < 0 and -seen or seen)
end

-- Where its head is after each tick. Worked out anew when its aim is another one, so every PC has the same way however late it hears of it
local function path_to(me, tick)
  local p = me.path
  if not p or p.x ~= me.from_x or p.y ~= me.from_y or p.side ~= me.side or p.first_x ~= me.first_x or p.first_y ~= me.first_y or p.then_x ~= me.then_x or p.then_y ~= me.then_y then
    p = {x = me.from_x, y = me.from_y, side = me.side, first_x = me.first_x, first_y = me.first_y, then_x = me.then_x, then_y = me.then_y, n = 0}
    p[0] = {x = p.x, y = p.y, way = p.side > 0 and 0 or 180, far = 0}
    me.path = p
  end
  while p.n < tick do
    local at, n = p[p.n], p.n + 1
    local to_x, to_y = p.then_x, p.then_y
    if n < LOOKS_AT then to_x, to_y = p.first_x, p.first_y end
    local off, most, far = (sees(to_x - at.x, to_y - at.y) - at.way + 180) % 360 - 180, bends(n), goes(n) / 60
    local way = fine(at.way + math.max(-most, math.min(most, off)))
    p[n] = {x = fine(at.x + far * math.cos(math.rad(way))), y = fine(at.y + far * math.sin(math.rad(way))), way = way, far = at.far + far}
    p.n = n
  end
  return p
end

local function was(p, tick)                          -- where its head was then, between two ticks too, which way it flew, and how far it had come
  tick = math.max(0, tick)
  local n = math.floor(tick)
  local a, b = p[n], p[n + 1] or p[n]
  local part, turn = tick - n, (b.way - a.way + 180) % 360 - 180
  return a.x + (b.x - a.x) * part, a.y + (b.y - a.y) * part, a.way + turn * part, a.far + (b.far - a.far) * part
end

local PUFFS, PUFF_EACH, PUFF_FOR = 3, 8, 61          -- dark puffs that fly off as he sends it, one after the other: ticks

local function puffs(me, age, x, y)                  -- another way for each flame, worked out from where he sent it (so every PC has the same)
  local way = math.rad((me.from_x * 37 + me.from_y * 59) % 360)
  for n = 1, PUFFS do
    local t = age - (n - 1) * PUFF_EACH
    local seen = t >= 0 and t < PUFF_FOR
    if seen then
      local far = 31 + 0.75 * t + 0.019 * t * t
      me:part_play("puff", n, "puff_" .. math.min(5, 1 + math.floor(t / 12)))
      me:part_move("puff", n, me.from_x + far * math.cos(way) - x, me.from_y + far * math.sin(way) - y, 6 * t)
      me:part_opacity("puff", n, 48 * math.max(0, math.min(1, t / 20, (PUFF_FOR - t) / 20)))
    end
    me:part_show("puff", n, seen)
  end
end

local function out(me)                               -- it is gone
  for n = 1, PUFFS do me:part_show("puff", n, false) end
  for n = 1, PIECES do me:part_show("flame", n, false) end
  me.burns, me.path = false, nil
end

local function burns(me)                             -- in each frame of each of his states: the band, and the head that hurts
  if not me.burns then
    if me.path then out(me) end
    return
  end
  local age = (me.lit + me:time_in_state()) * 60
  local left = (FLAME_FOR + FLAME_FADES) * 60 - age
  if left <= 0 then return out(me) end
  local p = path_to(me, math.ceil(age))
  local x, y = -me:dx("home"), -me:dy("home")        -- (he goes his own way meanwhile)
  local solid = math.min(1, left / (FLAME_FADES * 60)) * 100
  puffs(me, age, x, y)
  for n = 1, PIECES do
    local px, py, way, far = was(p, age - BAND * (PIECES - n + 0.5) / PIECES)
    me:part_move("flame", n, px - x, py - y, way)
    me:part_opacity("flame", n, solid * math.min(1, far / HALF_PIECE))           -- (the band comes out of the place he sends it from: a piece that is still there isn't seen, or all of them would lie on one spot)
    me:part_show("flame", n, true)
  end
  local hx, hy = was(p, age)
  local side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
  local ahead = side * (hx - x)
  me:attack_box(ahead - FLAME_THICK, hy - y - FLAME_THICK, ahead + FLAME_THICK, hy - y + FLAME_THICK)
end

enemy.states.cast = {
  on_enter = function(me) me.step = 0 end,
  each_frame = function(me)
    if me:time_in_state() < RAISES_FOR then runs_out(me) else me:velocity(0, 0) end
    if not shows(me, {{"raise", RAISES_FOR}, {"draw", SIGN_FOR}}) then return end
    me.burns, me.lit = true, 0
    me.from_x, me.from_y = eighth(-me:dx("home")), eighth(-me:dy("home"))
    me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1
    me.first_x, me.first_y = you(me)
    if not me:has_player() then me.first_x, me.first_y = me.from_x + me.side * FLAME_AHEAD, me.from_y end
    me.first_y = me.first_y - FLAME_OVER
    me.then_x, me.then_y = me.first_x, me.first_y
    return "sends"
  end,
}

enemy.states.sends = {                               -- the flame is out, and he can't be stopped yet
  on_enter = function(me)
    me.step = 0
    me:velocity(0, 0)
    me:sound(SPELL_SOUND)
    for n = 1, PIECES do me:part_play("flame", n, "flame_" .. n) end               -- (all from their first picture: they are one flame)
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    shows(me, {{"send", SENDS_FOR}, {"lower", LOWERS_FOR}})
    if me:time_in_state() < (LOOKS_AT - 1) / 60 - 0.001 then return end
    if me:has_player() then me.then_x, me.then_y = you(me) end
    me.step = 1                                      -- (he goes on lowering his arms)
    return "lowers"
  end,
}

enemy.states.lowers = {
  each_frame = function(me)
    me:velocity(0, 0)
    if shows(me, {{"lower", SENDS_FOR + LOWERS_FOR - (LOOKS_AT - 1) / 60}}) then return "glide" end
  end,
}
