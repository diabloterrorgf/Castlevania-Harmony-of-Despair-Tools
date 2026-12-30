-- The Owl Knight's owl. It sits behind his shoulder, and when he sends it, it swoops at you and curves up again
-- It aims at where you stood when it set off: take a step, and hit it while it climbs. It goes on without its knight.
local enemy = hod.enemy("enemy")

enemy.values = {side = 1, clock = 0, call = 0, way = 0, speed = 0, pace = 0, x = 0, y = 0, to_x = 0, to_y = 0, pause = 0, lost = 0}
enemy.first = "perch"

local AT_ONCE = 1e6                                  -- turns as fast as it likes
local HOMING = 12000                                 -- the nearer its place, the faster it turns: degrees a second, times the distance in pixels

local function floor(me)                             -- how far below it your feet are
  return me:dy("player") + 20
end

local function toward(v, goal, by)                   -- a speed that goes up or down to another one, by so much at most
  return v < goal and math.min(goal, v + by) or math.max(goal, v - by)
end

local function coasts(me, by)                        -- it only glides on; both speeds lose one part in "by" each tick
  local left = (1 - 1 / by) ^ (me:frame_time() * 60)
  me.x, me.y = me.x * left, me.y * left
  me:velocity(me.x, me.y)
end

-- One frame of flight to a place so far to the right of it and below it. turns: how many degrees a second it can turn. How far was it?
local function flies_to(me, x, y, turns)
  local off = (math.deg(math.atan(y, x)) - me.way + 180) % 360 - 180           -- (its way: 0 right, 90 down)
  local most = turns * me:frame_time()
  me.way = me.way + math.max(-most, math.min(most, off))
  me.x, me.y = math.cos(math.rad(me.way)) * me.speed, math.sin(math.rad(me.way)) * me.speed
  me:face(me.x > 0 and "right" or "left")
  me:velocity(me.x, me.y)
  return math.sqrt(x * x + y * y)
end

local function place(me)                             -- where it waits: above and behind its knight, who keeps so far from you
  return me:dx("player") + me.to_x, floor(me) - me.to_y
end

local function new_place(me, up)                     -- (it can't know where he is: he goes to and fro, so far from you)
  me.to_x = me.side * (me:random(KNIGHT_NEAREST, KNIGHT_FARTHEST) + BEHIND + me:random(-VARIES, VARIES))
  me.to_y = KNIGHT_UP + up + me:random(-VARIES, VARIES)
end

local function wakes(me, follows)                    -- its knight wakes too, and counts from now until he sends it
  me.side = me:dx("player") > 0 and -1 or 1          -- the side of you he is on: 1 right, -1 left
  me.clock, me.call = 0, FIRST_CALL
  return follows
end

local function called(me)
  return me.clock + me:time_in_state() >= me.call
end

-- A state in the air: a hit throws it about, and its clock goes on by the time it was in it (it goes with it to the other PCs)
local function air(begins, frame, steady)
  return {
    on_enter = function(me)
      if begins then begins(me) end
      if not steady and me:was_hit() then return "thrown" end                  -- (a hit is told in one frame only, and this is one of its own)
    end,
    each_frame = function(me)
      local follows = not steady and me:was_hit() and "thrown" or frame(me)
      if follows then me.clock = me.clock + me:time_in_state() + me:frame_time() end
      return follows
    end,
  }
end

enemy.states.perch = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:velocity(0, 0)
    show(me, "sleep")
    me.side = me:facing_player() == (me:dx("player") > 0) and 1 or -1            -- the way its knight looked as it sat down: 1 right, -1 left
  end,
  each_frame = function(me)
    if me:was_hit() then return wakes(me, "thrown") end
    local ahead = (me:dx("player") > 0) == (me.side > 0) and 1 or -1             -- (its knight is a bit ahead of it on that side, and you wake both at once)
    if math.abs(me:dx("player")) > 300 or math.abs(floor(me)) > 200 then me:face("player") end         -- (as he does)
    if math.abs(math.abs(me:dx("player")) - ahead * PERCH_BEHIND) <= WAKES and math.abs(floor(me) - PERCH_UP) <= WAKES then return wakes(me, "wake") end
  end,
}

enemy.states.wake = air(function(me) show(me, "wake") end, function(me)        -- it stretches, still behind his shoulder
  if me:time_in_state() >= RISES_AFTER then return "lift" end
end)

enemy.states.lift = air(function(me) me.x, me.y = 0, -RISE_SPEED end, function(me)
  coasts(me, RISE_SLOWS)
  if me:time_in_state() >= WAKE_FOR - RISES_AFTER then return "look" end
end)

enemy.states.look = air(function(me) show(me, "fly") end, function(me)
  coasts(me, RISE_SLOWS)
  if me:time_in_state() >= LOOKS_FOR then return "wait" end
end)

enemy.states.wait = air(function(me) me:face("player") end, function(me)
  coasts(me, HOVER_SLOWS)
  if called(me) then
    me.call = me.clock + me:time_in_state() + CALLS
    return "aim"
  end
  if me:time_in_state() < RESTS_FOR then return end
  new_place(me, PLACE_UP)                            -- is it still above its knight? If he went on, it goes after him, slowly
  local x, y = place(me)
  if x * x + y * y <= CLOSE_BY ^ 2 then return "wait" end
  me.speed, me.pace = BACK_SPEED, BACK_SPEED
  me.way = me:facing_player() == (me:dx("player") > 0) and 0 or 180
  return "curve"
end)

enemy.states.aim = air(function(me) me.pause = me:random(0, BEAT) end, function(me)          -- it ends its stroke first
  coasts(me, HOVER_SLOWS)
  if me:time_in_state() >= me.pause then return "swoop" end
end)

enemy.states.swoop = air(function(me)
  me.to_x = me:dx("player") + me:random(-BESIDE, BESIDE)
  me.to_y = floor(me) - ABOVE + me:random(-ABOVE_VARIES, ABOVE_VARIES)
  me.speed = 0
  show(me, "glide")
end, function(me)
  local dt = me:frame_time()
  me.speed = toward(me.speed, SWOOP_SPEED, SWOOP_FASTER * dt)
  local far = flies_to(me, me.to_x, me.to_y, AT_ONCE)
  me.to_x, me.to_y = me.to_x - me.x * dt, me.to_y - me.y * dt
  if far >= THERE and me:time_in_state() <= 10 then return end
  new_place(me, HOME_UP)
  me.pace = HOME_SPEED
  return "curve"
end)

enemy.states.curve = air(function(me) show(me, "fly") end, function(me)        -- until it flies straight up
  me.speed = toward(me.speed, me.pace, CURVE_SLOWS * me:frame_time())
  flies_to(me, 0, -1, CURVES)
  if me.y < 0 and math.abs(me.x) < 1 then return "home" end
end)

enemy.states.home = air(nil, function(me)
  local x, y = place(me)
  local far = math.max(1, math.sqrt(x * x + y * y))
  me.speed = toward(me.speed, math.max(BACK_SPEED, me.pace * math.min(1, far / ALMOST)), HOME_SLOWS * me:frame_time())
  flies_to(me, x, y, HOMING / far)
  local slow = me.pace == BACK_SPEED                 -- (it only went after its knight)
  if slow and called(me) then return "wait" end
  if far < ARRIVES or me:time_in_state() > 10 then return slow and "wait" or floor(me) < LOWEST and "rise" or "settle" end
end)

enemy.states.rise = air(nil, function(me)             -- too low over your head: up it goes first
  me.y = toward(me.y, -RISE_SPEED, RISE_FASTER * me:frame_time())
  me:velocity(me.x, me.y)
  if floor(me) >= LOWEST or me:time_in_state() > 5 then return "settle" end
end)

enemy.states.settle = air(function(me) me:face("player") end, function(me)     -- it glides to rest above your head
  coasts(me, RISE_SLOWS)
  if me:time_in_state() >= SETTLES_FOR then return "wait" end
end)

enemy.states.thrown = air(function(me)
  show(me, "fly")
  me.x, me.y = me:random(-THROWN, THROWN), me:random(-THROWN, THROWN)
  if me.x ~= 0 then me:face(me.x < 0 and "right" or "left") end      -- it looks back at what hit it
  me.lost = 0
end, function(me)
  if me.lost < 4 then                                -- two feathers a frame: they hurt nobody
    me.lost = me.lost + 2
    for n = 1, 2 do
      local across, sinks = me:random(-1, 1) * THROWN, me:random(24, 40)       -- (across it soon stops, and sinks evenly)
      me:shoot("feather " .. n, {speed = math.sqrt(across * across + sinks * sinks), angle = math.deg(math.atan(-sinks, across)), x = me:random(-4, 4), y = me:random(-4, 4)})
    end
  end
  coasts(me, HOVER_SLOWS)
  if me:time_in_state() >= THROWN_FOR then return "wait" end
end, true)
