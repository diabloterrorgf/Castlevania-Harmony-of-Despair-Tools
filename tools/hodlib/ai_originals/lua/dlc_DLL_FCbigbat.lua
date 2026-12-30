-- R. Phantom Bat (DLL_FCbigbat): its own AI, written down (docs/research/ai_copies/DLL_FCbigbat.md). Think 0x88A91AB0,
-- state +17600: 0 sleep / 1 hover (decision 0x88A922B0), 2 fly 0x88A91CE0, 3 swoop 0x88A91D90, 4 spit 0x88A91F70,
-- 5 dying (its own), 6 the Giant's wait 0x88A92020. Placement "Giant" (+17660): its own decision path.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCbigbat")
enemy.first = "sleep"
-- its own values (me.<name>) and what they start as
enemy.values = {giant = 0, lockroom = false, fx = 0, fy = 0, nxt = 0, tx = 0, ty = 0, wx = 0, wy = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.sleep = function(me)       -- state 0
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  me.giant = me:setting("Giant")
  me.lockroom = false                   -- +17624: cut a flight or swoop short outside its start room (a Giant only)
  if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 192
      and math.abs(me:dy("player")) < 192 then
    return "wake"
  end
  if me:was_hit() and me.giant == 0 then  -- (a hit wakes it; not a Giant)
    return "wake"
  end
end

enemy.states.wake = function(me)        -- its flight direction: toward 32 px above the player (0x88A92B30)
  me.fx = me:dx("player")
  me.fy = me:dy("player") - 32
  local n = math.sqrt(me.fx * me.fx + me.fy * me.fy)
  if n > 0 then
    me.fx = me.fx / n
    me.fy = me.fy / n
  end
  if me.giant == 1 then                 -- a Giant waits first (state 6), then flies
    me.nxt = 2
    me.lockroom = true
    return "giant_wait"
  end
  return "fly"
end

enemy.states.hover = function(me)       -- state 1
  me:velocity(0, 0)
  if me.giant == 1 then
    return "decide"
  end
  me:wait(1)
  return "decide"
end

enemy.states.decide = function(me)      -- 0x88A922B0: the spot where the player is now (+17648), the flight direction
  me.tx = me:dx("player")
  me.ty = me:dy("player")
  me.fx = me.tx
  me.fy = me.ty - 32
  local n = math.sqrt(me.fx * me.fx + me.fy * me.fy)
  if n > 0 then
    me.fx = me.fx / n
    me.fy = me.fy / n
  end
  me.nxt = 4                            -- spit
  if me.giant == 1 then
    if me.ty > 0 and me.ty < 160 and math.abs(me.tx) < 100 then
      me.nxt = 3                        -- swoop
    end
    me.lockroom = false
    if me:room("player") == me:room("home") and me:room() == me:room("home") then
      me.lockroom = true
    end
    return "giant_wait"
  end
  if me.ty > 0 and me.ty < 80 and math.abs(me.tx) < 80 then
    return "swoop"
  end
  return "spit"
end

enemy.states.giant_wait = function(me)  -- state 6: still 1.5 s (1 s on Hard), then what it decided
  me:velocity(0, 0)
  local gw = 1.5
  if me:hard_mode() then
    gw = 1
  end
  if me:time_in_state() >= gw then
    if me.nxt == 2 then
      return "fly"
    end
    if me.nxt == 3 then
      return "swoop"
    end
    return "spit"
  end
end

enemy.states.spit = function(me)        -- state 4: a fireball (type 8, id 23) aimed at the spot, unit-speed as its own
  me:velocity(0, 0)
  if me.tx < 0 then
    me:face("left")
  else
    me:face("right")
  end
  local a = angle(0 - me.ty, math.abs(me.tx))
  me:shoot("fireball", {speed = 1, angle = a, x = 0, y = 0})
  if me:hard_mode() then                -- on Hard two more, turned 30 degrees each way
    me:shoot("fireball", {speed = 1, angle = a + 30, x = 0, y = 0})
    me:shoot("fireball", {speed = 1, angle = a - 30, x = 0, y = 0})
  end
  me:wait(0.3)
  return "fly"
end

enemy.states.fly = function(me)         -- state 2: 120 px/s in a straight line, 0.5 s
  me:velocity(me.fx * 120, me.fy * 120)
  if me:time_in_state() >= 0.5 or me.lockroom and me:room() ~= me:room("home") then
    return "hover"
  end
end

enemy.states.swoop = {                  -- state 3: a 1 s wind-up, then the dive at the spot (never upward)
  on_enter = function(me)
    me:velocity(0, 0)
    me:wait(1)
    local n = math.sqrt(me.tx * me.tx + me.ty * me.ty)
    local ux = 0
    local uy = 0
    if n > 0 then
      ux = me.tx / n
      uy = me.ty / n
    end
    if uy < 0 then                      -- (its angle is clamped to straight across)
      ux = sign(ux)
      if ux == 0 then
        ux = 1
      end
      uy = 0
    end
    me.wx = 200 * ux
    me.wy = 200 * uy
  end,
  each_frame = function(me)
    me.wy = me.wy - 180 * me:frame_time()  -- it bends up
    me:velocity(me.wx, me.wy)
    if me:time_in_state() >= 1.2 or me.lockroom and me:room() ~= me:room("home") then
      return "hover"
    end
  end,
}
