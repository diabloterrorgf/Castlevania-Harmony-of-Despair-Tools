-- Fire Demon (frdm): its states are functions in +0xF430 (docs/research/ai_copies/frdm.md). Each frame its think
-- clears its acceleration, runs the state, then v += a * dt and caps |v| at the state's top speed (+0xF3CC). It has no
-- collision of its own: it flies through walls. Accelerations in px/s each second, speeds in px/s (/ 60 for velocity).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("frdm")
enemy.first = "appear"
-- its own values (me.<name>) and what they start as
enemy.values = {side = 0, ox = 0, oy = 0, top = 0, tx = 0, ty = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)
local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.appear = {                 -- its appearance: sound 211, fades in over 2 s, then hovers
  on_enter = function(me)
    me:velocity(0, 0)
    me:sound("SE_EN_F_DEMON_TOUJOU")
  end,
  each_frame = function(me)
    me:opacity(math.min(me:time_in_state() / 2, 1) * 100)
    if me:time_in_state() >= 2 then
      return "hover"
    end
  end,
}

enemy.states.hover = {                  -- rolls the point it keeps: 55-85 px from the player on its own side, 55-85 px above
  on_enter = function(me)
    me:face("player")
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    me.ox = -me.side * me:random(55, 85)
    me.oy = me:random(-85, -55)
    me.top = 200
  end,
  each_frame = function(me)             -- steers to that point (a = 5 x the offset - 2 v), at most 200 px/s
    me:face("player")
    local px = me:dx("player") + me.ox
    local py = me:dy("player") + me.oy
    local linger = 3                    -- it hovers at least 3 s, 1.5 s on Hard
    if me:hard_mode() then
      linger = 1.5
    end
    if me:time_in_state() > linger and math.sqrt(px * px + py * py) < 30 then
      if me:random_int(0, 4) < 2 then   -- 2 in 5: the dive
        me:own_attack(2)                -- its own dive (beside its own AI; refused unless it hovers)
        return "dive"
      end
      me:own_attack(1)                  -- its own close attack (beside its own AI; refused unless it hovers)
      return "close_in"                 -- 3 in 5: the close attack
    end
    local v_x = me:vx() + (5 * px - 2 * me:vx()) * me:frame_time()
    local v_y = me:vy() + (5 * py - 2 * me:vy()) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.top then
      v_x = v_x * me.top / s
      v_y = v_y * me.top / s
    end
    me:velocity(v_x, v_y)
  end,
}

enemy.states.dive = {                   -- half the time it first climbs to 85-115 px above the player, on the player's far side
  on_enter = function(me)
    if me:chance(50) then
      return "brake"
    end
    me:face("player")
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    me.ox = me.side * me:random(55, 85)
    me.oy = me:random(-115, -85)
    me.top = 200
    me:velocity(me:vx(), -100)          -- (it starts with 100 px/s up)
  end,
  each_frame = function(me)             -- steers there (a = 3 x the offset - 1.5 v) until within 40 px
    me:face("player")
    local px = me:dx("player") + me.ox
    local py = me:dy("player") + me.oy
    if math.sqrt(px * px + py * py) < 40 then
      return "brake"
    end
    local v_x = me:vx() + (3 * px - 1.5 * me:vx()) * me:frame_time()
    local v_y = me:vy() + (3 * py - 1.5 * me:vy()) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.top then
      v_x = v_x * me.top / s
      v_y = v_y * me.top / s
    end
    me:velocity(v_x, v_y)
  end,
}

enemy.states.brake = function(me)       -- brakes (a = -3 v) until slower than 10 px/s
  local v_x = me:vx()
  local v_y = me:vy()
  if math.sqrt(v_x * v_x + v_y * v_y) < 10 then
    return "wind_up_start"
  end
  me:velocity(v_x - 3 * v_x * me:frame_time(), v_y - 3 * v_y * me:frame_time())
end

enemy.states.wind_up_start = {          -- notes the player's spot, backs away from it at 100 px/s
  on_enter = function(me)
    me:face("player")
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    me.tx = me:dx("player") - me:dx("home")  -- (the spot, from its start)
    me.ty = me:dy("player") - me:dy("home")
    local d = math.max(me:distance("player"), 1)
    me:velocity(-me:dx("player") / d * 100, -me:dy("player") / d * 100)
  end,
  each_frame = function(me)             -- slows by 100 px/s each second for 1 s, then dives
    local v_x = me:vx()
    local v_y = me:vy()
    local s = math.max(math.sqrt(v_x * v_x + v_y * v_y), 0.001)
    if me:time_in_state() >= 1 then
      return "dive_start"
    end
    me:velocity(v_x - div(v_x, s) * 100 * me:frame_time(), v_y - div(v_y, s) * 100 * me:frame_time())
  end,
}

enemy.states.dive_start = {             -- its dive: sound 209, at most 600 px/s, 1000 px/s each second at the noted spot
  on_enter = function(me)
    me:sound("SE_EN_DEMON_KICK")
    me.top = 600
  end,
  each_frame = function(me)
    local px = me.tx + me:dx("home")
    local py = me.ty + me:dy("home")
    if px * me.side > 0 then            -- not past the spot yet
      local d = math.max(math.sqrt(px * px + py * py), 0.001)
      local v_x = me:vx() + px / d * 1000 * me:frame_time()
      local v_y = me:vy() + py / d * 1000 * me:frame_time()
      local s = math.sqrt(v_x * v_x + v_y * v_y)
      if s > me.top then
        v_x = v_x * me.top / s
        v_y = v_y * me.top / s
      end
      me:velocity(v_x, v_y)
    else                                -- past it: brakes (a = -3 v); below 40 px/s back to hovering
      local v_x = me:vx()
      local v_y = me:vy()
      if math.sqrt(v_x * v_x + v_y * v_y) < 40 then
        return "hover"
      end
      me:velocity(v_x - 3 * v_x * me:frame_time(), v_y - 3 * v_y * me:frame_time())
    end
  end,
}

enemy.states.close_in = {               -- rolls a point 30-75 px from the player on its own side, within 10 px of their height
  on_enter = function(me)
    me:face("player")
    me.side = sign(me:dx("player"))
    if me.side == 0 then
      me.side = 1
    end
    me.ox = -me.side * me:random(30, 75)
    me.oy = me:random(-10, 10)
    me.top = 200
  end,
  each_frame = function(me)             -- steers there (a = 6 x the offset - 3 v) until within 15 px of its height
    me:face("player")
    local px = me:dx("player") + me.ox
    local py = me:dy("player") + me.oy
    if math.abs(py) < 15 then
      return "close_stop"
    end
    local v_x = me:vx() + (6 * px - 3 * me:vx()) * me:frame_time()
    local v_y = me:vy() + (6 * py - 3 * me:vy()) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.top then
      v_x = v_x * me.top / s
      v_y = v_y * me.top / s
    end
    me:velocity(v_x, v_y)
  end,
}

enemy.states.close_stop = function(me)  -- brakes (a = -5 v) for 0.4 s
  local v_x = me:vx()
  local v_y = me:vy()
  me:velocity(v_x - 5 * v_x * me:frame_time(), v_y - 5 * v_y * me:frame_time())
  if me:time_in_state() > 0.4 then
    return "close_attack"
  end
end

-- its attack (the object its own code makes, +0xF45C) for 0.5 s, still braking
enemy.states.close_attack = function(me)
  -- (its attack is its own object: attack own 1 starts this whole close attack from its hover, beside its own AI)
  local v_x = me:vx()
  local v_y = me:vy()
  me:velocity(v_x - 5 * v_x * me:frame_time(), v_y - 5 * v_y * me:frame_time())
  if me:time_in_state() >= 0.5 then
    me:velocity(-me.side * 100, me:vy())
    return "close_back"
  end
end

-- thrown back at 100 px/s from the player, braking (a = -5 v), 0.3 s; then 1 s more
enemy.states.close_back = function(me)
  local v_x = me:vx()
  local v_y = me:vy()
  me:velocity(v_x - 5 * v_x * me:frame_time(), v_y - 5 * v_y * me:frame_time())
  if me:time_in_state() > 1.3 then
    return "hover"
  end
end
