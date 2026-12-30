-- Sits there like a woman bathing, but behind her is a great fish: it swims after you, breathes ice and darts through you
-- When its mouth opens, get out of the way in front of it. To turn round it needs more than a second: stay behind it.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, x = 0, y = 0, way = 0, clock = 0, step = 0, goes = "rests", wet = false}
enemy.first = "sit"

-- Are you in this box? ahead of it and behind it, above and below its point (measured to your feet; behind below 0: only ahead)
local function near(me, ahead, behind, up, down)
  local x, y = me.side * me:dx("player"), me:dy("player") + 20
  return x <= ahead and x >= -behind and y >= -up and y <= down
end

-- What hurts: she and the front of the great fish, and its tail low behind. While she sits there the fish isn't to be seen: only she does
local function hurts(me, alone)
  me:attack_box(alone and 8 or -20, -44, 36, 12)
  if not alone then me:attack_box(-50, -22, -18, 2) end
end

local function pulls(speed, pull, dt)                 -- a pull makes it faster, up to its limit; without one it slows down
  if pull == 0 then return speed * SLOWS ^ (60 * dt) end
  speed = speed + pull * dt
  if pull > 0 then return math.min(speed, SWIM_SPEED) end
  return math.max(speed, -SWIM_SPEED)
end

local function out(me)
  return me.wet and not me:in_water()
end

local function swims(me, x, y)                        -- one frame: pulled this way, right and down
  local dt = me:frame_time()
  me.x, me.y = pulls(me.x, x, dt), pulls(me.y, y, dt)
  if out(me) then                                     -- never out of the water she was placed in
    me.y = math.max(me.y, SWIM_SPEED / 2)
    if me.x * me:dx("home") < 0 then me.x = 0 end
  end
  me:velocity(me.x, me.y)
end

-- What she likes to do with you so far away: of 100 times. (A state to go to, or a way to swim until her tail has beaten once more)
local LIKES = {
  close = {{"breathe", 35}, {"gather", 22}, {"roams", 20}, {"comes", 15}, {"rests", 8}},
  middle = {{"gather", 25}, {"comes", 75}},
  far = {{"comes", 100}},
  away = {{"roams", 65}, {"rests", 35}},
}

local function how_far(me)
  if near(me, BREATH_AHEAD, 0, BREATH_UP, BREATH_DOWN) then return "close" end
  if near(me, DART_AHEAD, 0, DART_UP, DART_DOWN) then return "middle" end
  return near(me, COMES_AHEAD, 0, COMES_UP, COMES_UP) and "far" or "away"
end

local function what_now(me)
  local behind = -me.side * me:dx("player")
  if me.goes ~= "roams" and behind > 0 and behind <= SEES_BEHIND and math.abs(me:dy("player") + 20) <= SEES_UP then return "turn" end
  local left, what = me:random(0, 100), "rests"
  for _, like in ipairs(LIKES[how_far(me)]) do
    left = left - like[2]
    if left <= 0 then
      what = like[1]
      break
    end
  end
  if me.goes == "roams" and what ~= "breathe" and what ~= "gather" then return "roams" end      -- (once she is off she goes on to the next wall)
  return what
end

local WAYS = {                                        -- where each way of swimming pulls her: right, and down
  rests = function() return 0, 0 end,
  roams = function(me) return me.side * PULL, 0 end,
  comes = function(me)                                -- nearer to you, and to your height
    local x, y = me:dx("player"), me:dy("player") + 20
    return x > COMES_NEAR and PULL or x < -COMES_NEAR and -PULL or 0, y > OFF_LEVEL and PULL or y < -OFF_LEVEL and -PULL or 0
  end,
}

enemy.states.sit = {
  on_enter = function(me)
    me.wet = me:in_water()
    me:gravity(false)
    me:hover()
    me:face("player")
    me.side = me:dx("player") > 0 and 1 or -1         -- the way it looks: 1 right, -1 left
    show(me, "sit")
  end,
  each_frame = function(me)
    hurts(me, true)
    if me:was_hit() or math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES then return "wake" end
  end,
}

enemy.states.wake = {
  each_frame = function(me)
    hurts(me, true)
    if me:time_in_state() >= WAKE_FOR then return "swim" end
  end,
}

enemy.states.swim = {                                 -- one beat of her tail after the other; before each she looks what there is to do
  on_enter = function(me)
    show(me, "swim")
    me.goes, me.clock = "rests", 0
  end,
  each_frame = function(me)
    hurts(me)
    swims(me, WAYS[me.goes](me))
    if me.goes == "roams" and (me:wall_ahead() or out(me) and me.side * me:dx("home") < 0) then return "turn_back" end
    me.clock = me.clock - me:frame_time()
    if me.clock > 0 then return end
    local what = what_now(me)
    if not WAYS[what] then return what end
    if what ~= me.goes then me.x, me.y = 0, 0 end
    me.goes, me.clock = what, LAP
    show(me, "swim")
  end,
}

local function turns(me)                              -- she looks the other way now
  me:turn()
  me.side = -me.side
  return "swim"
end

enemy.states.turn = {
  on_enter = function(me) show(me, "turn") end,
  each_frame = function(me)
    hurts(me)
    swims(me, 0, 0)
    if me:time_in_state() >= TURNS_FOR then return turns(me) end
  end,
}

enemy.states.turn_back = {                            -- at a wall: as soon as the beat of her tail is over
  each_frame = function(me)
    hurts(me)
    swims(me, 0, 0)
    if me:time_in_state() >= me.clock then return turns(me) end
  end,
}

enemy.states.gather = {                               -- it beats its tail quickly and takes aim
  on_enter = function(me)
    show(me, "gathers")
    local up, ahead = me:dy("player") + 20 - AIMS_ABOVE, math.max(0, me.side * me:dx("player"))
    me.way = math.max(-STEEPEST, math.min(STEEPEST, math.deg(math.atan(up, ahead))))
  end,
  each_frame = function(me)
    hurts(me)
    swims(me, 0, 0)
    if me:time_in_state() >= GATHERS_FOR then return "dart" end
  end,
}

enemy.states.dart = {
  on_enter = function(me)
    show(me, "swims")
    me.step = 0
  end,
  each_frame = function(me)
    hurts(me)
    local dt, t = me:frame_time(), me:time_in_state()
    if t < DARTS_FOR and not out(me) then                             -- faster and faster, up to its limit
      me.step = math.min(DART_SPEED, me.step + DART_PULL * dt)
      me.x, me.y = me.side * math.cos(math.rad(me.way)) * me.step, math.sin(math.rad(me.way)) * me.step
      me:velocity(me.x, me.y)
      return
    end
    swims(me, 0, 0)
    if math.abs(me.x) < STILL and math.abs(me.y) < STILL or t > DARTS_FOR + 2 then return "swim" end       -- (beside the water she would never be still)
  end,
}

-- Shows its pictures one after the other, by the state's own clock. true: the last one is over
local function shows(me, list)
  local t, n = me:time_in_state(), 1
  while n <= #list and t >= list[n][2] - 0.001 do
    t, n = t - list[n][2], n + 1
  end
  if n > #list then return true end
  if n ~= me.step then
    me.step = n
    show(me, list[n][1])
  end
  return false
end

enemy.states.breathe = {
  on_enter = function(me) me.step = 0 end,
  each_frame = function(me)
    hurts(me)
    swims(me, 0, 0)
    local before = me.step
    if shows(me, {{"open", OPENS_FOR}, {"waits", WAITS_FOR}, {"breathes", BREATHES_FOR}, {"close", CLOSES_FOR}}) then return "swim" end
    if before == 2 and me.step == 3 then me:shoot("ice breath", {speed = 0}) end
  end,
}
