-- Sleeps on its perch until you are near, then swoops at you again and again
-- It dives at where you were when it chose, and climbs slowly after that. A hit throws it off, feathers fly, and it has to find its balance.
local enemy = hod.enemy("enemy")

enemy.values = {to_x = 0, to_y = 0, way = 0, speed = 0, x = 0, y = 0, left = 0, pause = 0, lost = 0}
enemy.first = "sleep"

local GLIDE = RISE_SLOWS / 60                        -- a glide from speed v comes to rest after v * GLIDE
local LAST = SWOOP_SPEED * GLIDE                     -- how far it glides at the end of its climb

local function slow(me, v, by)                       -- what is left of a speed that loses one part in "by" each tick
  return v * (1 - 1 / by) ^ (me:frame_time() * 60)
end

local function coasts(me, by)                        -- it only glides on, slower and slower
  me.x, me.y = slow(me, me.x, by), slow(me, me.y, by)
  me:velocity(me.x, me.y)
end

local function takes_off(me, x, y)                   -- from here on it is in the air
  me:gravity(false)
  me:walls(false)
  me.x, me.y = x, y
end

local function state(begins, frame)                  -- whatever it does, a hit throws it off
  return {
    on_enter = function(me)
      begins(me)
      if me:was_hit() then return "thrown" end       -- (a hit is told in one frame only, and this is one of its own)
    end,
    each_frame = function(me)
      if me:was_hit() then return "thrown" end
      return frame(me)
    end,
  }
end

enemy.states.sleep = state(function(me)
  show(me, "sleep")
  me:face("player")
end, function(me)
  if math.abs(me:dx("player")) <= WAKES and math.abs(me:dy("player") + 20) <= WAKES then return "wake" end
end)

enemy.states.wake = state(function(me) show(me, "rise") end, function(me)      -- it stretches, still on its perch
  if me:time_in_state() >= RISES_AFTER then return "lift" end
end)

enemy.states.lift = state(function(me) takes_off(me, 0, -RISE_SPEED) end, function(me)
  coasts(me, RISE_SLOWS)
  if me:time_in_state() >= WAKE_FOR - RISES_AFTER then return "look" end
end)

enemy.states.look = state(function(me) show(me, "fly") end, function(me)       -- it looks at you for a moment
  coasts(me, RISE_SLOWS)
  if me:time_in_state() >= LOOKS_FOR then return "hover" end
end)

enemy.states.hover = state(function(me) me.pause = me:random(-WINGS_UP, BEAT) end, function(me)                -- until its wings are up: then it chooses where to
  coasts(me, HOVER_SLOWS)
  if me:time_in_state() >= me.pause then return "swoop" end
end)

enemy.states.swoop = state(function(me)
  me.to_x = me:dx("player") + me:random(-BESIDE, BESIDE)
  me.to_y = me:dy("player") + 20 - ABOVE + me:random(-ABOVE_VARIES, ABOVE_VARIES)
  me.way, me.speed = math.atan(me.to_y, me.to_x), 0
  me:face(me.to_x > 0 and "right" or "left")
  show(me, me.to_y > 0 and "glide" or "fly")         -- downwards it holds its wings still
end, function(me)
  local dt = me:frame_time()
  me.speed = math.min(SWOOP_SPEED, me.speed + SWOOP_FASTER * dt)
  me.x, me.y = math.cos(me.way) * me.speed, math.sin(me.way) * me.speed
  me:velocity(me.x, me.y)
  me.to_x, me.to_y = me.to_x - me.x * dt, me.to_y - me.y * dt
  if me.to_x ^ 2 + me.to_y ^ 2 < THERE ^ 2 or me:time_in_state() > 10 then return "climb" end
end)

enemy.states.climb = state(function(me)              -- it beats its wings up to its height, and glides to rest
  show(me, "fly")
  local below = CLIMB - (me:dy("player") + 20)       -- its height is above the floor you stand on
  me.left = below > 0 and below + LAST or 0          -- so far still to rise: nothing if it is high enough
end, function(me)
  local dt = me:frame_time()
  local up, glides = -me.y, math.max(0, me.left / GLIDE)                       -- glides: the speed that just carries it there
  if up < glides then up = math.min(up + SWOOP_FASTER * dt, glides, SWOOP_SPEED)
  else up = slow(me, up, RISE_SLOWS) end
  if me.left <= LAST then me:face("player") end
  me.x, me.y = slow(me, me.x, RISE_SLOWS), -up
  me.left = me.left - up * dt
  me:velocity(me.x, me.y)
  if math.abs(up) <= STILL * 1.1 and me.left <= STILL * GLIDE and me:time_in_state() >= RESTS_FOR then return "hover" end
end)

enemy.states.thrown = {
  on_enter = function(me)
    show(me, "fly")
    takes_off(me, me:random(-THROWN, THROWN), me:random(-THROWN, THROWN))
    if me.x ~= 0 then me:face(me.x < 0 and "right" or "left") end      -- it looks back at what hit it
    me.lost = 0
  end,
  each_frame = function(me)
    if me:was_hit() and me:time_in_state() > 0 then return "thrown" end
    if me.lost < 4 then                              -- two feathers a frame
      me.lost = me.lost + 2
      for n = 1, 2 do
        local across, sinks = me:random(-1, 1) * THROWN, me:random(24, 40)     -- (across it soon stops, and sinks evenly)
        me:shoot("feather " .. n, {speed = math.sqrt(across * across + sinks * sinks), angle = math.deg(math.atan(-sinks, across)), x = me:random(-4, 4), y = me:random(-4, 4)})
      end
    end
    coasts(me, HOVER_SLOWS)
    if me:time_in_state() >= THROWN_FOR then return "hover" end
  end,
}
