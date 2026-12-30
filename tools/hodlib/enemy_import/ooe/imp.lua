-- A small flying devil: it appears out of nothing near you, keeps its distance, watches you, and then darts at you or tries to sit on your head
-- It backs off a little before it darts: strike then. While it sits on you it does you no harm; strike it, or it lets go by itself soon.
local enemy = hod.enemy("enemy")

local WATCHES_LEAST, WATCHES_MOST = 1, 4.6           -- seconds beside you before it tries something
local RESTS_LEAST, RESTS_MOST = 0.4, 1.5             -- seconds
local CALMS = 3.9                                    -- how fast it calms down where it stays (3.9: half its speed is gone in less than a fifth of a second)
local HALTS_FOR = 0.6                                -- seconds from full speed to a halt

enemy.values = {x = 0, y = 0, bob = 0, clock = 0, pause = 0, way_x = 0, way_y = 0, speed = 0, left = 0}
enemy.first = "sleep"

local function to_you(me)                             -- the way to your chest, and how far it is
  local x, y = me:dx("player"), me:dy("player") + 20 - CHEST
  return x, y, math.max(1, math.sqrt(x * x + y * y))
end

local function alone(me)                             -- nobody within about a screen of it: then it hangs still, and comes no farther through the walls
  if math.abs(me:dx("player")) <= 384 and math.abs(me:dy("player") + 20) <= 240 and me:distance("player") < 1000 then return false end
  me:velocity(0, 0)
  return true
end

local function fly(me, most)                          -- it bobs up and down, less when it is fast
  local dt = me:frame_time()
  if most then me.x, me.y = math.max(-most, math.min(most, me.x)), math.max(-most, math.min(most, me.y)) end
  me.clock = me.clock + dt
  local high = BOB * math.max(0, 1 - math.sqrt(me.x ^ 2 + me.y ^ 2) / BOB_STOPS) * math.sin(2 * math.pi * me.clock / BOB_LAP)
  me:velocity(me.x, me.y + (high - me.bob) / dt)
  me.bob = high
end

local function calms_down(me)                        -- slower and slower
  local keeps = math.exp(-CALMS * me:frame_time())
  me.x, me.y = me.x * keeps, me.y * keeps
end

enemy.states.sleep = {
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    show(me, "fly")
    me:face("player")
    me:hide()
  end,
  each_frame = function(me)
    fly(me)
    if math.abs(me:dx("player")) <= WAKES_X and math.abs(me:dy("player") + 20 - CHEST) <= WAKES_Y then return "appear" end
  end,
}

enemy.states.appear = {
  on_enter = function(me)
    me:opacity(0)
    me:show()
    me:sound("SAR_EN_IMP_APPER")
  end,
  each_frame = function(me)
    fly(me)
    me:opacity(100 * math.min(1, me:time_in_state() / APPEARS_FOR))
    if me:time_in_state() >= APPEARS_FOR then
      me:opacity(100)
      return "watch"
    end
  end,
}

enemy.states.watch = {                                -- not too near and not too far, and a little above you
  on_enter = function(me)
    me:harmless(false)
    me.pause = me:random(WATCHES_LEAST, WATCHES_MOST)
  end,
  each_frame = function(me)
    if alone(me) then return end
    me:face("player")
    local dt, x, y, far = me:frame_time(), to_you(me)
    if far > FAR then
      me.x, me.y = me.x + x / COMES * 60 * 60 * dt, me.y + y / COMES * 60 * 60 * dt
    elseif far < NEAR then
      me.x, me.y = me.x - x / far * BACKS * dt, me.y - y / far * BACKS * dt
    else
      calms_down(me)
      if y < ABOVE then me.y = me.y - RISES * dt end
      me.pause = me.pause - dt                        -- (only here, where it wants to be)
    end
    if y < ABOVE and math.abs(x) < NEAR then me.x = me.x + (x > 0 and -RISES or RISES) * dt end      -- (straight under you it would hang there for good: it goes round you)
    fly(me, FLY_SPEED)
    if me.pause <= 0 and y > ABOVE then return me:chance(50) and "dart" or "grab" end
  end,
}

enemy.states.rest = {                                 -- after each try it hangs where it is for a moment
  on_enter = function(me) me.pause = me:random(RESTS_LEAST, RESTS_MOST) end,
  each_frame = function(me)
    me:face("player")
    calms_down(me)
    fly(me)
    if me:time_in_state() >= me.pause then return "watch" end
  end,
}

enemy.states.dart = {                                 -- on one straight line: back a little, then faster and faster through the place where you were, and to a halt behind it
  on_enter = function(me)
    local x, y, far = to_you(me)
    me.way_x, me.way_y = x / far, y / far
    me.speed, me.left = -DART_SPEED, far
  end,
  each_frame = function(me)
    local dt = me:frame_time()
    me:face("player")
    if me.left > 0 then
      if me:every(FLAPS_EACH) then me:sound("SAR_EN_IMP_ATTACK") end
      me.speed = math.min(DART_SPEED, me.speed + DART_PULL * dt)
      me.left = me.left - me.speed * dt
    else
      me.speed = math.max(0, me.speed - DART_SPEED / HALTS_FOR * dt)
    end
    me.x, me.y = me.way_x * me.speed, me.way_y * me.speed
    fly(me)
    if me.left <= 0 and me.speed <= 0 then return "rest" end
  end,
}

enemy.states.grab = {
  on_enter = function(me) end,
  each_frame = function(me)
    me:face("player")
    if me:was_hit() then return "watch" end
    if me:every(FLAPS_EACH) then me:sound("SAR_EN_IMP_ATTACK") end
    local x, y, far = to_you(me)
    if far < CATCHES then return "cling" end
    me.x, me.y = x / far * GRAB_X, y / far * GRAB_Y
    fly(me)
    if me:time_in_state() >= GRAB_FOR then return "rest" end
  end,
}

enemy.states.cling = {
  on_enter = function(me)
    me:harmless(true)                                -- (as in its own game; "watch" ends it, the only way out)
  end,
  each_frame = function(me)
    local x, y, far = to_you(me)
    me.x, me.y = 0, 0
    if me:every(CONFUSES_EACH) then me:sound("SAR_EN_IMP_CONF") end
    if far > LETS_GO or me:was_hit() or me:time_in_state() >= CLINGS_FOR then return "watch" end
    me:velocity(x / 2 / me:frame_time(), (y - SITS_UP) / 2 / me:frame_time())
  end,
}
