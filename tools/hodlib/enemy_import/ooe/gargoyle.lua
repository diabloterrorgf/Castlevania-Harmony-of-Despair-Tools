-- A stone statue until you come near. Then it cracks, flies up and swoops at you again and again
-- It hangs above you, stops for half a second, and dives to where you stand then: run on as it comes down.
local enemy = hod.enemy("enemy")

enemy.values = {x = 0, y = 0, to_x = 0, to_y = 0, clock = 0, pose = "", loose = false, fell = false}
enemy.first = "statue"

local function near(me, wide, high)
  return math.abs(me:dx("player")) <= wide and math.abs(me:dy("player") + 20) <= high
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function picture(me, name)                     -- shows it, if it isn't there already
  if me.pose == name then return end
  me.pose = name
  show(me, name)
end

local function slow(me, v, by)                       -- what is left of a speed that loses one part in "by" each tick
  return v * (1 - 1 / by) ^ (me:frame_time() * 60)
end

local function aim(me)                               -- another place in the air above you, and all the time to get there
  me.to_x = me:random(-BESIDE, BESIDE)
  me.to_y = -(ABOVE + me:random(0, ABOVE_MORE))
  me.clock = 0
end

local function steer(me, v, off)                     -- one way of its flight: at full speed from afar, slower the nearer its place is
  local want = math.max(-FLY_SPEED, math.min(FLY_SPEED, off / EASES))
  local most = PULL * me:frame_time()
  return v + math.max(-most, math.min(most, want - v))
end

enemy.states.statue = {
  on_enter = function(me)
    picture(me, "statue")
    me:face("player")
    me:gravity(false)
    me:walls(false)
  end,
  each_frame = function(me)
    if near(me, WAKES_X, WAKES_Y) then return "crack" end      -- (its picture has no box, as in its own game: no blow reaches the stone)
  end,
}

enemy.states.crack = {                               -- at once when you are close, else after a while
  on_enter = function(me)
    picture(me, "cracks")
    me.clock = near(me, WAKES_NOW, WAKES_NOW) and 0 or me:random(CRACK_LEAST, CRACK_MOST)
  end,
  each_frame = function(me)
    if me:time_in_state() >= me.clock then return "wake" end
  end,
}

enemy.states.wake = {
  on_enter = function(me) picture(me, "wake") end,
  each_frame = function(me)
    if me:time_in_state() >= WAKE_FOR then return "rise" end
  end,
}

enemy.states.rise = {
  on_enter = function(me)
    me:face("player")
    picture(me, "rise")
    me:sound("SAR_EN_GGIL_DAI")                      -- its pedestal breaks
    me.x, me.y = 0, -RISE_SPEED
  end,
  each_frame = function(me)
    me.y = slow(me, me.y, SLOWS)
    me:velocity(0, me.y)
    if me:time_in_state() >= RISE_FOR then return "hover" end
  end,
}

enemy.states.hover = {                               -- from place to place; at some of them it stops, and dives
  on_enter = function(me)
    picture(me, me.loose and "fly" or "fly_off")     -- (after a dive its wings beat already; the first time its pedestal still falls to pieces under it)
    me.loose = true
    aim(me)
  end,
  each_frame = function(me)
    if me.pose == "fly_off" and me:time_in_state() >= FLY_LAP - 0.05 then picture(me, "fly") end      -- (a bit early: the game begins a picture that goes round one tick before its end, and its first ones show the broken stone)
    if me.pose == "fly_off" and not me.fell and me:time_in_state() >= FALLS_AT then
      me.fell = true
      me:sound("SAR_EN_GGIL_OUT2")                   -- (and the pieces come down)
    end
    if alone(me) then return end
    me:face("player")
    local x, y = me:dx("player") + me.to_x, me:dy("player") + 20 + me.to_y
    me.x, me.y = steer(me, me.x, x), steer(me, me.y, y)
    me:velocity(me.x, me.y)
    me.clock = me.clock + me:frame_time()
    if x * x + y * y <= THERE ^ 2 then
      if me:chance(DIVES) then return "stop" end
      aim(me)
    elseif me.clock > TRIES_FOR then
      aim(me)
    end
  end,
}

enemy.states.stop = {
  on_enter = function(me) picture(me, "stop") end,
  each_frame = function(me)
    me:face("player")
    me.x, me.y = slow(me, me.x, SLOWS), slow(me, me.y, SLOWS)
    me:velocity(me.x, me.y)
    if me:time_in_state() >= STOP_FOR then return "dive" end
  end,
}

enemy.states.dive = {
  on_enter = function(me)
    picture(me, "dive")
    me.x = math.max(-DIVE_MOST, math.min(DIVE_MOST, me:dx("player") / DIVE_X))
    me.y = math.max(0, math.min(DIVE_MOST, (me:dy("player") + 20) / DIVE_Y))
  end,
  each_frame = function(me)
    me.y = me.y - DIVE_PULL * me:frame_time()
    me:velocity(me.x, me.y)
    if me.y < 0 then return "leave" end
  end,
}

enemy.states.leave = {
  on_enter = function(me) picture(me, "fly") end,
  each_frame = function(me)
    me.y = math.max(-FLY_SPEED, me.y - DIVE_PULL * me:frame_time())
    me:velocity(me.x, me.y)
    me.x = slow(me, me.x, LEAVE_SLOWS)
    if me:time_in_state() >= LEAVE_FOR then return "hover" end
  end,
}
