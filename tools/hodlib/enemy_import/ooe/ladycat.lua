-- Lies in wait, runs and leaps at you, and either swipes on the spot or pounces
-- Before a pounce it crouches for more than half a second: jump then, and it slides past under you.
local enemy = hod.enemy("enemy")

enemy.values = {speed = 0, rise = 0, side = -1, step = 0}
enemy.first = "lurk"

local function near(me, ahead, behind, up, down)     -- are you in this box round it? (measured to your feet)
  local x, y = math.abs(me:dx("player")), me:dy("player") + 20
  if not me:facing_player() then x = -x end
  return x <= ahead and x >= -behind and y >= -up and y <= down
end

local function attack(me)                            -- each frame a small chance for each attack that could reach you
  local now = ATTACKS * me:frame_time() * 60
  if near(me, SWIPE_AHEAD, SWIPE_ROUND, SWIPE_UP, SWIPE_ROUND) and me:chance(now) then return "swipe" end
  if near(me, POUNCE_AHEAD, 0, POUNCE_UP, POUNCE_DOWN) and me:chance(now) then return "pounce" end
end

local function wants_to_leap(me)                     -- over a gap; now and then when you are far above or below; seldom just so
  local ticks = me:frame_time() * 60
  if me:ledge_ahead() then me.rise = GAP_LEAP
  elseif math.abs(me:dy("player") + 20) > OFF_LEVEL and me:chance(LEAPS * ticks) then me.rise = HIGH_LEAP
  elseif me:chance(PLAYS * ticks) then me.rise = SMALL_LEAP
  else return false end
  return true
end

local function go(me, speed)
  if me:wall_ahead() or me:ledge_ahead() then me:stop() else me:walk_forward(speed) end
end

enemy.states.lurk = {
  on_enter = function(me)
    me:stop()
    show(me, "stand")
  end,
  each_frame = function(me)
    if me:was_hit() or near(me, SEES_AHEAD, SEES_BEHIND, SEES_UP, SEES_DOWN) then return "start" end
  end,
}

enemy.states.start = {
  on_enter = function(me)
    me:gravity(true)                                 -- (after a leap)
    show(me, "start")
  end,
  each_frame = function(me)
    go(me, RUN_SPEED)
    if me:time_in_state() < START_FOR then return end
    if not me:facing_player() and not near(me, UNDER_AHEAD, UNDER_BEHIND, UNDER_AHEAD, UNDER_DOWN) then return "turn" end
    return "run"
  end,
}

enemy.states.run = {
  on_enter = function(me) show(me, "run") end,
  each_frame = function(me)
    local what = attack(me)
    if what then return what end
    if wants_to_leap(me) then return "leap" end
    go(me, me:hard_mode() and RUN_SPEED * 1.5 or RUN_SPEED)
    if me:time_in_state() >= LAP then                -- after each round of its steps it looks where you are
      if not me:facing_player() then return "turn" end
      if me:wall_ahead() then return "turn" end
      return "run"
    end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    local x = me:dx("player")
    if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end     -- the way it looks: 1 right, -1 left
    me:gravity(false)                                -- it falls as in its own game
    show(me, "rising")
  end,
  each_frame = function(me)
    if me:was_hit() then return "thrown" end
    if me.rise < 0 and me:time_in_state() > 0.1 and me:on_ground() then
      me:stop()
      return "start"
    end
    local before = me.rise
    me.rise = me.rise - FALL * me:frame_time()
    if before >= 0 and me.rise < 0 then show(me, "falling") end
    me:velocity(me.side * (me:hard_mode() and RUN_SPEED * 1.5 or RUN_SPEED), -me.rise)
  end,
}

enemy.states.thrown = {                              -- struck in the air it is thrown back and lands on its feet
  on_enter = function(me)
    me.speed = THROWN_SPEED
    show(me, "land")
  end,
  each_frame = function(me)
    if me.rise < 0 and me:on_ground() then return "land" end
    me.rise = me.rise - FALL * me:frame_time()
    me:velocity(-me.side * me.speed, -me.rise)
    me.speed = me.speed * THROWN_KEEPS ^ (me:frame_time() * 60)
  end,
}

-- Shows its pictures one after the other, by the state's own clock, so no frame is lost between two. true: the last one is over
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

enemy.states.turn = {
  on_enter = function(me)
    me:stop()
    me:turn()
    show(me, "turn")
  end,
  each_frame = function(me)
    if me:time_in_state() >= TURN_FOR then return "start" end
  end,
}

enemy.states.swipe = {
  on_enter = function(me)
    me:stop()
    me.step = 0
  end,
  each_frame = function(me)
    if shows(me, {{"wind_up", READY_FOR}, {"swipe", SWIPE_FOR}, {"swipe_on", SWIPE_ON_FOR}, {"swipe_end", SWIPE_END_FOR}}) then return "start" end
  end,
}

enemy.states.pounce = {
  on_enter = function(me)
    me:stop()
    me.step = 0
  end,
  each_frame = function(me)
    local crouch = me:hard_mode() and {"crouch_fast", CROUCH_FOR / 2} or {"crouch", CROUCH_FOR}
    if shows(me, {crouch, {"low", LOW_FOR}, {"off", OFF_FOR}}) then return "fly" end
  end,
}

enemy.states.fly = {
  on_enter = function(me)
    me.speed = me:hard_mode() and POUNCE_SPEED_HARD or POUNCE_SPEED
    local x = me:dx("player")
    if x ~= 0 then me.side = me:facing_player() == (x > 0) and 1 or -1 end     -- (its copies go by it when nobody is left alive)
    show(me, "leap")
  end,
  each_frame = function(me)
    go(me, me.speed)
    if me:time_in_state() >= LEAP_FOR then return "stretched" end
  end,
}

enemy.states.stretched = {
  on_enter = function(me) show(me, "stretch") end,
  each_frame = function(me)
    go(me, me.speed)
    if me:time_in_state() >= STRETCH_FOR then return "slide" end
  end,
}

enemy.states.slide = {                               -- it runs out on the floor, slower and slower
  on_enter = function(me) show(me, "slide") end,
  each_frame = function(me)
    me.speed = me.speed * SLIDE_KEEPS ^ (me:frame_time() * 60)
    go(me, me.speed)
    if me:time_in_state() >= SLIDE_FOR then return "land" end
  end,
}

enemy.states.land = {
  on_enter = function(me)
    me:gravity(true)
    me:stop()
    show(me, "land")
  end,
  each_frame = function(me)
    if me:time_in_state() >= LAND_FOR then return "start" end
  end,
}

-- Copies of itself trail behind it when it pounces, and fade while it slides
local COPIES = {states = {fly = 2, stretched = 2, slide = 2}, pictures = {leap = true, stretch = true, slide = true}, solid = 93, weak = 25, fades = 32 / 60}
