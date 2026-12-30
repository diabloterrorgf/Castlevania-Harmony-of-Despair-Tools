-- Swims past you just under the water, then turns its nose up and leaps out behind you
-- It never aims: stay where it has already passed, or jump over it. On Hard it leaps before it reaches you.
local enemy = hod.enemy("enemy")

enemy.values = {side = -1, x = 0, y = 0, clock = 0, leaps = true, walled = false, stranded = false, wet = false, tries = 0, lost = false, out = false}
enemy.first = "arrive"

local function bob(me)                                -- where it is in its small wave, in pixels below its own height
  return WAVE * math.sin(2 * math.pi * me.clock / WAVE_FOR)
end

local function to_height(me, y)                       -- the speed that brings it to this height (pixels below its home) in one frame
  return (me:dy("home") + y) / me:frame_time()
end

local function tilt(me)                               -- its nose points the way it goes
  turned(me, me.side * math.deg(math.atan(me.y, me.x)))
end

enemy.states.arrive = function(me)
  me:gravity(false)
  me.wet = me:in_water()
  me:face("player")
  me.side = me:dx("player") > 0 and 1 or -1           -- the way it looks: 1 right, -1 left
  return "swim"
end

enemy.states.swim = {
  on_enter = function(me)
    me:walls(false)
    turned(me, 0)
    show(me, "swim")
    me.x = SWIM_SPEED + me:random(-SWIM_VARIES, SWIM_VARIES)
  end,
  each_frame = function(me)
    local ahead = me.side * me:dx("player")           -- below 0: it has passed you
    if ahead > 0 then me.walled = false end
    if me:wall_ahead() and me:time_in_state() > 0.1 or ahead < -FAR_PAST and not me.walled then      -- it comes back
      me.walled = me:wall_ahead()                     -- (with you behind that wall it swims on to the next one)
      me:turn()
      me.side, me.leaps = -me.side, true
      me:velocity(me.side * me.x, 0)
      return "swim"
    end
    me.clock = me.clock + me:frame_time()
    me:velocity(me.side * me.x, to_height(me, bob(me)))
    if me.leaps and ahead < (me:hard_mode() and LEAPS_BEFORE or -LEAPS_PAST) then return "nose_up" end
  end,
}

enemy.states.nose_up = {
  on_enter = function(me)
    show(me, "nose_up")
    me.y = 0
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.x = math.max(SLOWEST, me.x * SLOWS ^ (60 * dt))
    me.y = me.y - PULLS_UP * dt
    me:velocity(me:wall_ahead() and 0 or me.side * me.x, 0)
    tilt(me)
    if -me.y >= me.x * math.tan(math.rad(STEEP)) then return "leap" end
  end,
}

enemy.states.leap = {
  on_enter = function(me)
    show(me, "leap")
    me.out = not me:in_water()
    me:walls(true)
    me.x, me.y, me.leaps = LEAP_AHEAD, -LEAP_UP, false
    if me.stranded then                               -- from the shore: just as far as its own place in the water
      me.stranded = false
      me.x = math.min(LEAP_AHEAD, math.abs(me:dx("home")) * FALLS / LEAP_UP / 2)
    end
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me.y = me.y + FALLS * dt
    me:velocity(me:wall_ahead() and 0 or me.side * me.x, me.y)
    tilt(me)
    if not me.out and me.wet and not me:in_water() then      -- out of the water: a splash, and another where it comes down
      me.out = true
      me:sound("SAR_EN_FKFSH_DROP")
    end
    if me.y > 0 and me:dy("home") <= SURFACE and (me:in_water() or not me.wet) then return "dive" end
    if me:dy("home") < -LOST then                     -- it fell out of the level
      me.lost = true
      return "dive"
    end
    if me.y > 0 and me:time_in_state() > 0.2 and me:on_ground() then return "ashore" end
  end,
}

enemy.states.ashore = {                               -- it came down beside the water: it flops there for a moment, then leaps back
  on_enter = function(me)
    show(me, "nose_up")
    turned(me, 0)
    me:velocity(0, 0)
    local x = me:dx("home")
    if x ~= 0 and (x > 0) ~= (me.side > 0) then
      me:turn()
      me.side = -me.side
    end
    me.stranded, me.tries = true, me.tries + 1
  end,
  each_frame = function(me)
    me:velocity(0, 0)
    if me:time_in_state() < DIVE_FOR * 2 then return end
    if me.tries > 2 then                              -- something is in its way: back to its place at once
      me.lost = true
      return "dive"
    end
    return "leap"
  end,
}

enemy.states.dive = {                                 -- back in the water it levels out
  on_enter = function(me)
    me:walls(false)
    show(me, "nose_up")
    if me.out and me.wet and not me.lost then me:sound("SAR_EN_FKFSH_DROP") end
    if me.lost then
      me.lost = false
      me:teleport_home()
    end
    me.clock = 0
  end,
  each_frame = function(me)
    local t = math.min(1, me:time_in_state() / DIVE_FOR)
    me:velocity(me:wall_ahead() and 0 or me.side * me.x, me:dy("home") / math.max(me:frame_time(), DIVE_FOR * (1 - t)))
    turned(me, me.side * math.deg(math.atan(me.y, me.x)) * (1 - t))
    if t >= 1 then
      me.tries, me.stranded = 0, false
      return "swim"
    end
  end,
}
