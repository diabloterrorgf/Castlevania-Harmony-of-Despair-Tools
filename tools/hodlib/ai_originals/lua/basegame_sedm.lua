-- Sea Demon (sedm): its own handler states (docs/research/ai_copies/sedm.md). No collision of its own. Speeds in px/s
-- (the script divides by 60). It steers to a spot beside and above the player: acceleration = k1 x (the offset to the
-- spot) - k2 x its velocity, then its speed limit.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("sedm")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {ox = 0, oy = 0, t = 0, ax = 0, ay = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.wait = function(me)        -- its wait states: until it has a target
  me:velocity(0, 0)
  if me:has_player() then
    return "hover"
  end
end

enemy.states.hover = {                  -- a new spot on its near side, 55-85 px out and 55-85 px above the player
  on_enter = function(me)
    me:play("hover")
    me.ox = 0 - sign(me:dx("player")) * me:random(55, 85)
    if me:dx("player") == 0 then
      me.ox = me:random(55, 85)
    end
    me.oy = 0 - me:random(55, 85)
    me.t = 0
  end,
  each_frame = function(me)             -- gains 5.0 / 2.0, at most 200 px/s; attacks after 3 s (1.5 s on Hard) near its spot
    if not me:has_player() then
      return "wait"
    end
    me:face("player")
    local k1 = 5
    local k2 = 2
    local lim = 200
    local gx = me:dx("player") + me.ox
    local gy = me:dy("player") + me.oy
    local v_x = me:vx()
    local v_y = me:vy()
    v_x = v_x + (k1 * gx - k2 * v_x) * me:frame_time()
    v_y = v_y + (k1 * gy - k2 * v_y) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > lim then
      v_x = v_x * lim / s
      v_y = v_y * lim / s
    end
    me:velocity(v_x, v_y)
    me.t = me.t + me:frame_time()
    local wait_t = 3
    if me:hard_mode() then
      wait_t = 1.5
    end
    if me.t > wait_t and math.sqrt(gx * gx + gy * gy) < 30 then
      if me:random_int(0, 4) < 2 then   -- its own roll: random % 5 < 2
        me.ox = 0 - sign(me:dx("player")) * me:random(55, 85)
        me.oy = 0 - me:random(85, 115)
        return "dive_rise"
      end
      me.ox = 0 - sign(me:dx("player")) * me:random(70, 115)
      me.oy = 0 - me:random(70, 130)
      me:own_attack(1)                  -- its own strike (beside its own AI; refused unless it hovers)
      return "strike_close"
    end
  end,
}

enemy.states.dive_rise = function(me)   -- dive step 1: gains 3.0 / 1.5 to its climb spot; within 40 px: step 2
  me:face("player")
  local gx = me:dx("player") + me.ox
  local gy = me:dy("player") + me.oy
  local v_x = me:vx()
  local v_y = me:vy()
  v_x = v_x + (3 * gx - 1.5 * v_x) * me:frame_time()
  v_y = v_y + (3 * gy - 1.5 * v_y) * me:frame_time()
  local s = math.sqrt(v_x * v_x + v_y * v_y)
  if s > 200 then
    v_x = v_x * 200 / s
    v_y = v_y * 200 / s
  end
  me:velocity(v_x, v_y)
  if math.sqrt(gx * gx + gy * gy) < 40 then
    return "dive_settle"
  end
end

enemy.states.dive_settle = function(me)  -- step 2: brakes until it moves under 10 px/s, then aims at the player's spot
  local v_x = me:vx() * (1 - 1.5 * me:frame_time())
  local v_y = me:vy() * (1 - 1.5 * me:frame_time())
  me:velocity(v_x, v_y)
  if math.sqrt(v_x * v_x + v_y * v_y) < 10 then
    me:face("player")
    me.ax = me:dx("player")             -- its goal: where the player is now
    me.ay = me:dy("player")
    me:play("dive")
    me:sound("SE_EN_DEMON_KICK")
    return "diving"
  end
end

enemy.states.diving = function(me)      -- step 4: swoops at its goal, at most 600 px/s; within 40 px of it: hover
  me.ax = me.ax - me:vx() / 60
  me.ay = me.ay - me:vy() / 60
  local v_x = me:vx()
  local v_y = me:vy()
  v_x = v_x + (3 * me.ax - 1.5 * v_x) * me:frame_time()
  v_y = v_y + (3 * me.ay - 1.5 * v_y) * me:frame_time()
  local s = math.sqrt(v_x * v_x + v_y * v_y)
  if s > 600 then
    v_x = v_x * 600 / s
    v_y = v_y * 600 / s
  end
  me:velocity(v_x, v_y)
  if math.sqrt(me.ax * me.ax + me.ay * me.ay) < 40 or me:time_in_state() > 3 then
    return "hover"
  end
end

-- strike step 1: gains 6.0 / 3.0 to its strike spot; within 15 px: the strike
enemy.states.strike_close = function(me)
  me:face("player")
  local gx = me:dx("player") + me.ox
  local gy = me:dy("player") + me.oy
  local v_x = me:vx()
  local v_y = me:vy()
  v_x = v_x + (6 * gx - 3 * v_x) * me:frame_time()
  v_y = v_y + (6 * gy - 3 * v_y) * me:frame_time()
  local s = math.sqrt(v_x * v_x + v_y * v_y)
  if s > 200 then
    v_x = v_x * 200 / s
    v_y = v_y * 200 / s
  end
  me:velocity(v_x, v_y)
  if math.sqrt(gx * gx + gy * gy) < 15 then
    return "strike"
  end
end

enemy.states.strike = function(me)      -- steps 2-5: its jointed body's strike, timed (0.4, 0.5, 0.3 s and its last step)
  me:velocity(0, 0)
  me:face("player")
  if me:time_in_state() > 2.2 then
    return "hover"
  end
end
