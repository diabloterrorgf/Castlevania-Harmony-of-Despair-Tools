-- Sleeps until you are near, then fights with fire: a punch, a thrown flame, a slide, a charge right through you, and a leap that sets the floor alight
-- Before the leap and the charge it shakes with rage: that is your warning. After the leap keep off the floor beside it. When it breathes, hit it.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, rests = 0, step = 0, x = 0, rise = 0, spin = 0, last = 0, next = 0}
enemy.first = "sleep"

local function side(me)                              -- where it looks: 1 right, -1 left; as before while you are exactly above or below it
  local x = me:dx("player")
  if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end
  return me.side
end

local function above(me)                             -- how far your feet are above its own point, its chest (you are seen at the middle of your body)
  return -(me:dy("player") + 20)
end

local function in_reach(me, ahead, up, down)         -- are you ahead of it, no farther than that?
  local x, y = me:dx("player") * side(me), above(me)
  return x >= 0 and x <= ahead and y <= up and y >= -down
end

local function glide(me, speed, after, lasts, before) -- one frame of a move that starts fast and runs out, like a quarter of a circle. before: how long it has moved in the state before
  local t = math.min((me:time_in_state() + me:frame_time() - after + (before or 0)) / lasts, 1)
  if t < 0 then return me:stop() end
  if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(math.max(0, speed * math.cos(t * math.pi / 2))) end
end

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

local function rest(me, times)
  me.rests = times
  return "rest"
end

enemy.states.sleep = {
  on_enter = function(me) show(me, "stand") end,
  each_frame = function(me)
    local y = above(me)
    if me:was_hit() or math.abs(me:dx("player")) <= WAKES and y <= WAKES_UP and y >= -WAKES_DOWN then return "think" end
  end,
}

-- Its attacks: how far ahead you may stand, how far above and below, and how much it likes it
local ATTACKS = {
  {"punch", PUNCH_X, PUNCH_UP, PUNCH_DOWN, 30},
  {"throw", THROW_X, THROW_UP, THROW_DOWN, 20},
  {"shake", CHARGE_X, CHARGE_UP, CHARGE_DOWN, 16},   -- (then it charges)
  {"crouch", SLIDE_X, SLIDE_UP, SLIDE_DOWN, 12},     -- (then it slides)
  {"rage", LEAP_X, LEAP_UP, LEAP_DOWN, 12},          -- (then it leaps)
}
local STEPS = 30                                     -- how much it likes to take a step instead

enemy.states.think = function(me)                    -- one choice among all that could reach you, and a step
  me:stop()
  local all, can = STEPS, {}
  for _, a in ipairs(ATTACKS) do
    if in_reach(me, a[2], a[3], a[4]) then
      can[#can + 1] = a
      all = all + a[5]
    end
  end
  local pick = me:random(0, all) - STEPS
  for _, a in ipairs(can) do
    if pick >= 0 and pick <= a[5] then return a[1] end
    pick = pick - a[5]
  end
  if me:chance(50) then me:face("player") end
  return "step"
end

enemy.states.step = {
  on_enter = function(me)
    show(me, "step")
    if me:ledge_ahead() then me:turn() end           -- never over an edge
  end,
  each_frame = function(me)
    glide(me, STEP_SPEED, 0, STEP_FOR)
    if me:animation_done() then return "think" end
  end,
}

enemy.states.punch = {                               -- no rest after it: it may punch again at once
  on_enter = function(me)
    me:stop()
    show(me, "punch")
  end,
  each_frame = function(me)
    if me:time_in_state() >= PUNCH_FOR then return "think" end
  end,
}

enemy.states.throw = {                               -- it gathers fire in its hand, then throws: the flame dips and rises
  on_enter = function(me)
    me:stop()
    me.step, me.last = 0, 0
  end,
  each_frame = function(me)
    if me.last == 0 and me:time_in_state() >= LIFTS_FOR + GATHERS_FOR + THROWS_AFTER then
      me.last = 1
      me:shoot("flame", {speed = math.sqrt(FLAME_AHEAD ^ 2 + FLAME_DOWN ^ 2), angle = -math.deg(math.atan(FLAME_DOWN, FLAME_AHEAD)), x = FLAME_X, y = FLAME_Y})
    end
    if shows(me, {{"throw", LIFTS_FOR}, {"gather", GATHERS_FOR}, {"throw_on", THROW_FOR}}) then return rest(me, THROW_RESTS) end
  end,
}

enemy.states.crouch = {
  on_enter = function(me)
    me:stop()
    show(me, "ready")
  end,
  each_frame = function(me)
    if me:time_in_state() >= CROUCH_FOR then return "slide" end
  end,
}

enemy.states.slide = {
  on_enter = function(me) show(me, "slide") end,
  each_frame = function(me)
    glide(me, SLIDE_SPEED, SLIDE_AFTER, SLIDE_FOR)
    if me:animation_done() then return rest(me, RESTS) end
  end,
}

local function rages(next)                       -- it shakes with rage: out of its way
  return {
    on_enter = function(me)
      me:stop()
      show(me, "rage")
    end,
    each_frame = function(me)
      if me:time_in_state() >= SHAKE_FOR then return next end
      me:offset(me:random(-1, 1), 0)
    end,
  }
end

enemy.states.shake = rages("charge")

enemy.states.charge = {                              -- stretched out in the air, until a wall or for most of its way
  on_enter = function(me)
    me:offset(0, 0)                                  -- it has shaken enough
    show(me, "fly")
  end,
  each_frame = function(me)
    glide(me, CHARGE_SPEED, CHARGE_AFTER, CHARGE_FOR)
    local t = me:time_in_state()
    if t >= CHARGE_FLIES or t > CHARGE_AFTER and me:wall_ahead() then
      me.last = t
      return "roll"
    end
  end,
}

enemy.states.roll = {                                -- then it comes down, rolls over and stands up
  on_enter = function(me) show(me, "roll") end,
  each_frame = function(me)
    glide(me, CHARGE_SPEED, CHARGE_AFTER, CHARGE_FOR, me.last)
    if me:time_in_state() >= ROLL_FOR then return rest(me, RESTS) end
  end,
}

enemy.states.rage = rages("leap")

local function tilts(me, degrees)                    -- (its copies are turned as it was)
  me.tilt = degrees
  turned(me, degrees)
end

local function leaps_up(me, speed)
  side(me)
  me:gravity(false)                                  -- it flies as in its own game
  show(me, "spin")
  me.rise, me.x, me.spin, me.last = speed, LEAP_AHEAD, 0, 1e9
end

local function spins(me, keeps)                      -- one frame: ahead, slower and slower, turning over and over. true: it hit a wall
  local ticks = me:frame_time() * 60
  me.x = me.x * keeps ^ ticks
  me.spin = (me.spin + SPIN * me:frame_time()) % 360
  tilts(me, me.side * me.spin)
  me:velocity(me:wall_ahead() and 0 or me.side * me.x, -me.rise)
  return me:wall_ahead()
end

enemy.states.leap = {
  on_enter = function(me)
    me:offset(0, 0)
    leaps_up(me, LEAP_SPEED)
  end,
  each_frame = function(me)
    local now = me:dy("home")
    if me:time_in_state() > 0.1 and me.rise > 60 and math.abs(now - me.last) < 0.5 then return "stuck" end      -- a ceiling
    me.last = now
    me.rise = me.rise - FALL * me:frame_time()
    if me.rise <= 0 then return "hang" end
    if spins(me, AHEAD_KEEPS) then return "bounce" end
  end,
}

enemy.states.hang = {                                -- at the top it waits for a moment and looks where you are
  on_enter = function(me) me.rise = 0 end,
  each_frame = function(me)
    if spins(me, HANG_KEEPS) then return "bounce" end
    if me:time_in_state() >= HANGS_FOR then return "drop" end
  end,
}

enemy.states.stuck = {
  on_enter = function(me) me:velocity(0, 0) end,
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() >= HANGS_FOR then return "drop" end
  end,
}

enemy.states.bounce = {                              -- it holds on to the wall, then leaps off it to the other side
  on_enter = function(me)
    side(me)
    tilts(me, 0)
    me:turn()
    me.side = -me.side
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() >= HANGS_FOR then return "off" end
  end,
}

enemy.states.off = {
  on_enter = function(me) leaps_up(me, BOUNCE_SPEED) end,
  each_frame = function(me)
    me.rise = me.rise - FALL * me:frame_time()
    if me.rise <= 0 then return "hang" end
    if spins(me, AHEAD_KEEPS) and me:time_in_state() > 0.1 then return "stuck" end
  end,
}

enemy.states.drop = {
  on_enter = function(me)
    tilts(me, 0)
    me:face("player")
    show(me, "fall")
    me.rise, me.last = -DROP_SPEED, 1e9
  end,
  each_frame = function(me)
    local now = me:dy("home")
    if me:time_in_state() > 0.05 and (me:on_ground() or math.abs(now - me.last) < 0.5) then return "stomp" end      -- the floor, or something it can't fall through
    me.last = now
    me.rise = me.rise - FALL * me:frame_time()
    me:velocity(0, -me.rise)
  end,
}

enemy.states.stomp = {                               -- fire runs along the floor to both sides, pillar after pillar, lower and lower
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "land")
    me.next = 0
  end,
  each_frame = function(me)
    local t = me:time_in_state()
    if me.next < RUNS_FOR and t >= me.next then      -- (by its own time, not by the frame's: so each PC of an online game has them all, at the same places)
      local x = RUNS_FIRST + RUNS_SPEED * me.next
      local pillar = "pillar " .. (1 + math.min(2, math.floor(3 * me.next / RUNS_FOR)))
      me.next = me.next + me:random(RUNS_LEAST, RUNS_MOST)
      me:shoot(pillar, {speed = 0, x = x, y = FEET})
      me:shoot(pillar, {speed = 0, x = -x, y = FEET})
    end
    if t >= LANDED_FOR then return rest(me, RESTS) end
  end,
}

enemy.states.rest = {                                -- it breathes, and looks for you before each breath
  on_enter = function(me)
    me:stop()
    show(me, "stand")
    me.next = BREATH
  end,
  each_frame = function(me)
    if me:time_in_state() < me.next then return end
    me:face("player")
    me.next = me.next + BREATH
    me.rests = me.rests - 1
    if me.rests <= 0 then return "think" end
  end,
}

-- Copies of itself trail behind it in its charge and in its leap
local COPIES = {states = {charge = 1, roll = 1, leap = 2, hang = 2, stuck = 2, bounce = 2, off = 2, drop = 2, stomp = 2},
                pictures = {fly = true, roll = true, spin = true, fall = true, land = "down"}, solid = 71, weak = 23}
