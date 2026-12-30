-- R. Queen Medusa (DLL_FCmedusa): her own AI, written down (docs/research/ai_copies/DLL_FCmedusa.md). Think 0x88B11A08,
-- state +17600: 0 wait, 4 pause 0x88B11DA0, 2 attack + fly 0x88B11BE0, 1 decide again, 3 dying (her own); decision
-- 0x88B12088, wake 0x88B127C8, direction 0x88B128A0, bob 0x88B12A10, snakes 0x88B12AD8. She flies through walls and never
-- turns her picture. Her snakes are shot (0, 75) of Origins, not one of our shots yet: the shoot lines are comments.
-- Her own states (`own state N`, 2026-12-09; AI_ENGINE_SHARED_RULES.md section 8,
-- docs/research/ai_copies/DLL_FCmedusa_OWN_STATE.md): her pause with her wake look (4), her wind-up, own snakes
-- and flight (2), then rounds of her own loop (1). When the engine refuses one (an online guest, an older
-- engine) no time passed (t0) and the script copy below runs instead
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCmedusa")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {period = 0, home_flight = 0, ux = 0, uy = 0, a_deg = 0, fly_time = 0, fly_speed = 0, phase = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function angle(y, x) return (x ~= 0 or y ~= 0) and math.deg(math.atan(y, x)) or 0 end

enemy.states.start = {                  -- state 0's entry: her home room is the room she starts in; her body picture hidden
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:velocity(0, 0)
    me:hide()
    me.period = 1.5                     -- her bob: 16 px up and down, once each 1.5 s (1 s on Hard), only while she flies
    if me:hard_mode() then
      me.period = 1
    end
  end,
  each_frame = function(me)             -- state 0: still until her player is in her room within 80 px across, 40 up or down
    me:velocity(0, 0)
    if me:has_player() and me:room("player") == me:room() and math.abs(me:dx("player")) < 80
        and math.abs(me:dy("player")) < 40 then
      me.home_flight = 1                -- (waking always counts as a flight in her home room)
      return "aim"
    end
  end,
}

-- state 1: right after a flight: a home-room flight when she and her player are there
enemy.states.decide = function(me)
  local t0 = me:time_in_state()
  me:own_state(1)                       -- (a round of her own loop: her decision, pause, snakes and flight)
  if me:time_in_state() - t0 >= 0.05 then
    return "decide"
  end
  me.home_flight = 0
  if me:has_player() and me:room("player") == me:room("home") and me:room() == me:room("home") then
    me.home_flight = 1
  end
  return "aim"
end

enemy.states.aim = function(me)         -- her direction, rounded down to a whole degree, and her flight time
  if me.home_flight == 1 then           -- sideways to the player's side, drifting back to her starting height
    me.ux = 1
    if me:dx("player") < 0 then
      me.ux = -1
    end
    me.uy = math.max(-1, math.min(1, me:dy("home") / 64))
  else                                  -- straight at the player
    me.ux = me:dx("player")
    me.uy = me:dy("player")
  end
  me.a_deg = 0
  if me.ux * me.ux + me.uy * me.uy > 1e-05 then
    local a = angle(me.uy, me.ux)
    if a < 0 then
      a = a + 360
    end
    a = math.floor(a)
    me.a_deg = a
    me.ux = math.cos(math.rad(a))
    me.uy = math.sin(math.rad(a))
  else
    me.ux = 0
    me.uy = 0
  end
  me.fly_time = me:random_int(100, 149) * 0.01  -- 1.00 to 1.49 s (0.30 to 0.99 s on Hard)
  if me:hard_mode() then
    me.fly_time = me:random_int(30, 99) * 0.01
  end
  return "pause"
end

enemy.states.pause = function(me)       -- state 4: her body shown, still for 1.5 s (1 s on Hard)
  me:velocity(0, 0)
  local t0 = me:time_in_state()
  me:own_state(4, me.home_flight)       -- (her own pause: her waiting picture hidden, her body shown)
  if me:time_in_state() - t0 >= 0.05 then
    return "attack_own"
  end
  me:show()
  if me:hard_mode() then
    me:wait(1)
  else
    me:wait(1.5)
  end
  return "attack"
end

enemy.states.attack_own = function(me)  -- state 2 by her own code: the wind-up, her own snakes, the flight
  local t0 = me:time_in_state()
  me:own_state(2, me.a_deg)
  if me:time_in_state() - t0 >= 0.05 then
    return "decide"
  end
  return "attack"
end

enemy.states.attack = {                 -- state 2, first second: animation 1, then animation 0 and the snakes
  on_enter = function(me)
    me:velocity(0, 0)
    me:play("wind_up")
    me:wait(1)
    me:play("fly")
    me:face("left")                     -- two snakes at 60 px/s, one to the left and one to the right (her shot (0, 75))
    me:shoot("medusa snake", {speed = 60, x = 0, y = 0})
    me:face("right")
    me:shoot("medusa snake", {speed = 60, x = 0, y = 0})
    me:face("player")
    -- on Hard four
    -- more: (+-120, -100) and (+-60, -250) px/s
    me.fly_speed = 80                   -- 80 px/s (120 on Hard) in the direction she chose
    if me:hard_mode() then
      me.fly_speed = 120
    end
  end,
  each_frame = function(me)             -- state 2, the flight: fixed direction; her bob runs; ends on time or out of her room
    me:velocity(me.ux * me.fly_speed, me.uy * me.fly_speed)
    me.phase = me.phase + me:frame_time()
    if me.phase > me.period then
      me.phase = me.phase - me.period
    end
    me:offset(0, math.sin(math.rad(div(me.phase, me.period) * 360)) * 16)
    if me:time_in_state() >= me.fly_time then
      return "decide"
    end
    if me.home_flight == 1 and me:room() ~= me:room("home") then
      return "decide"
    end
  end,
}
