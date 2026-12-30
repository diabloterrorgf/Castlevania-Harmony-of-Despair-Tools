-- Buer (buer): its own AI, written down (docs/research/ai_copies/buer.md). Its think sub_822C9C58 switches on its
-- state +0xF3A4 (0 start delay, 1 roll, 2 speed-up, 3 charge, 4 slow-down, 5 death); its side +0xF3BC (+-1), its speed
-- +0xF3CC (px/s), its spin rate +0xF3D4 (rad/s), its wheel angle +0xF3C0, its ramp time +0xF3D0. Its speed-up and
-- slow-down add a step every frame (not scaled by the frame's length), as here. Its death is its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("buer")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0, delay = 0, ang = 0, speed = 0, t = 0, spin = 0, fx = 0, t3 = 0}

enemy.states.start = {                  -- activation: speed 30, a start delay random(1, 4) s; its side from its facing
  on_enter = function(me)
    me:gravity(true)
    me:walls(true)
    me:stop()
    me.side = 1                         -- (+1 right, -1 left: the side it faces)
    if me:has_player() and me:dx("player") > 0 ~= me:facing_player() then
      me.side = -1
    end
    me.delay = me:random(1, 4)
    me.ang = 0                          -- its wheel's turn, degrees
  end,
  each_frame = function(me)             -- state 0: still until its delay runs out (no wall bounce yet)
    me:stop()
    if me:time_in_state() >= me.delay then
      me.speed = 30
      return "roll"
    end
  end,
}

enemy.states.roll = function(me)        -- state 1: rolls at 30 px/s, its wheel turning 2 rad/s
  me:walk_forward(math.abs(me.speed))
  me.ang = me.ang + me.side * 2 * me:frame_time() * 57.29578
  me:rotate(me.ang)
  if me:wall_ahead() then               -- its wall bounce (any state from here on): turns, sparks
    me:turn()
    me.side = -me.side
    local n = 0
    while n < 10 do                     -- (ten of its particles, 22 px behind it)
      local k = 2
      if me:random_int(0, 9) < 5 then
        k = 5
      end
      me:effect(k, {x = -22 * me.side, y = 0})
      n = n + 1
    end
  end
  if me:has_player() and me:facing_player() and me:distance("player") < 128 then
    me.t = 0                            -- a player within 128 px on the side it rolls toward: speeds up
    me.spin = 2
    me.fx = 0
    return "speedup"
  end
end

enemy.states.speedup = function(me)     -- state 2: each frame speed + 90 t^2 and spin + 4 t^2, to 120 px/s (about 0.37 s)
  me.t = me.t + me:frame_time()
  me.speed = me.speed + me.t * me.t * 90
  me.spin = me.spin + me.t * me.t * 4
  if me.speed > 120 then
    me.speed = 120
    me.spin = 6
  end
  me:walk_forward(math.abs(me.speed))
  me.ang = me.ang + me.side * me.spin * me:frame_time() * 57.29578
  me:rotate(me.ang)
  me.fx = me.fx + me:frame_time()       -- its fire trail: a particle every 0.1 s
  if me.fx > 0.1 then
    me.fx = 0
    local k = 2                         -- (its particle: animation 5 or 2, even odds)
    if me:random_int(0, 9) < 5 then
      k = 5
    end
    me:effect(k)
  end
  if me:wall_ahead() then
    me:turn()
    me.side = -me.side
    local n = 0
    while n < 10 do                     -- (ten of its particles, 22 px behind it)
      local k = 2
      if me:random_int(0, 9) < 5 then
        k = 5
      end
      me:effect(k, {x = -22 * me.side, y = 0})
      n = n + 1
    end
  end
  if me.speed >= 120 then
    me.t3 = 0
    return "charge"
  end
end

enemy.states.charge = function(me)      -- state 3: 120 px/s, spin 6 rad/s, for 3 s; a particle every 0.25 s
  me:walk_forward(120)
  me.ang = me.ang + me.side * 6 * me:frame_time() * 57.29578
  me:rotate(me.ang)
  me.fx = me.fx + me:frame_time()
  if me.fx > 0.25 then
    me.fx = 0
    local k = 2                         -- (its particle: animation 5 or 2, even odds)
    if me:random_int(0, 9) < 5 then
      k = 5
    end
    me:effect(k)
  end
  if me:wall_ahead() then
    me:turn()
    me.side = -me.side
    local n = 0
    while n < 10 do                     -- (ten of its particles, 22 px behind it)
      local k = 2
      if me:random_int(0, 9) < 5 then
        k = 5
      end
      me:effect(k, {x = -22 * me.side, y = 0})
      n = n + 1
    end
  end
  me.t3 = me.t3 + me:frame_time()
  if me.t3 > 3 then
    me.t = 0
    return "slowdown"
  end
end

enemy.states.slowdown = function(me)    -- state 4: each frame speed - 4.5 t^2 and spin - 0.2 t^2, to 30 px/s (about 1 s)
  me.t = me.t + me:frame_time()
  me.speed = me.speed - me.t * me.t * 4.5
  me.spin = me.spin - me.t * me.t * 0.2
  local back = false
  if me.speed < 30 then
    me.speed = 30
    back = true
  end
  me:walk_forward(math.abs(me.speed))
  me.ang = me.ang + me.side * me.spin * me:frame_time() * 57.29578
  me:rotate(me.ang)
  me.fx = me.fx + me:frame_time()
  if me.fx > 0.05 then
    me.fx = 0
    local k = 2                         -- (its particle: animation 5 or 2, even odds)
    if me:random_int(0, 9) < 5 then
      k = 5
    end
    me:effect(k)
  end
  if me:wall_ahead() then
    me:turn()
    me.side = -me.side
    local n = 0
    while n < 10 do                     -- (ten of its particles, 22 px behind it)
      local k = 2
      if me:random_int(0, 9) < 5 then
        k = 5
      end
      me:effect(k, {x = -22 * me.side, y = 0})
      n = n + 1
    end
  end
  if back then
    return "roll"
  end
end
