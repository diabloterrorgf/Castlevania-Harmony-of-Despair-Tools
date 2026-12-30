-- Thunder Demon (thdm): its own AI, written down (docs/research/ai_copies/thdm.md). A chain of handler functions in
-- +0xF430 run from its think; every handler steers toward a goal point next to the player like a spring (6 x the gap,
-- less 3 x its velocity, in px/s^2) under its speed limit. It has no collision of its own. Its death is always its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("thdm")
enemy.first = "wait"
-- its own values (me.<name>) and what they start as
enemy.values = {cap = 0, ox = 0, oy = 0}

local function sign(x) return x > 0 and 1 or x < 0 and -1 or 0 end  -- 1, -1 or 0

enemy.states.wait = function(me)        -- its wait states: until it has a target
  me:gravity(false)
  me:walls(false)
  me:velocity(0, 0)
  if me:has_player() then
    return "hover"
  end
end

-- hover entry: animation 0, 300 px/s at most, a goal 55-85 px to its side of the player, 55-85 px above
enemy.states.hover = {
  on_enter = function(me)
    me:play("hover")
    me.cap = 300
    local side = sign(me:dx("player"))
    if side == 0 then
      side = 1
    end
    me.ox = -side * me:random(55, 85)
    me.oy = -me:random(55, 85)
  end,
  each_frame = function(me)
    if not me:has_player() then
      return "wait"
    end
    me:face("player")
    local ex = me:dx("player") + me.ox  -- (from it to its goal point beside / above the player)
    local ey = me:dy("player") + me.oy
    local v_x = me:vx()
    local v_y = me:vy()
    v_x = v_x + (6 * ex - 3 * v_x) * me:frame_time()  -- its steering: 6 x the gap, less 3 x its velocity
    v_y = v_y + (6 * ey - 3 * v_y) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.cap then                  -- its speed limit
      v_x = v_x * me.cap / s
      v_y = v_y * me.cap / s
    end
    me:velocity(v_x, v_y)
    local gap = math.sqrt(ex * ex + ey * ey)
    local wait_for = 3                  -- its hover time: 3 s (1.5 s on Hard), and close to its goal
    if me:hard_mode() then
      wait_for = 1.5
    end
    if me:time_in_state() > wait_for and gap < 30 then
      if me:random_int(0, 4) < 2 then   -- 2 in 5 a dive, else a strike
        return "dive_rise"
      end
      return "strike_close"
    end
  end,
}

enemy.states.dive_rise = {              -- dive step 1: to 85-115 px above the player
  on_enter = function(me)
    me.ox = 0
    me.oy = -me:random(85, 115)
  end,
  each_frame = function(me)
    me:face("player")
    local ex = me:dx("player") + me.ox  -- (from it to its goal point beside / above the player)
    local ey = me:dy("player") + me.oy
    local v_x = me:vx()
    local v_y = me:vy()
    v_x = v_x + (6 * ex - 3 * v_x) * me:frame_time()  -- its steering: 6 x the gap, less 3 x its velocity
    v_y = v_y + (6 * ey - 3 * v_y) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.cap then                  -- its speed limit
      v_x = v_x * me.cap / s
      v_y = v_y * me.cap / s
    end
    me:velocity(v_x, v_y)
    local gap = math.sqrt(ex * ex + ey * ey)
    if gap < 40 then
      return "dive_pause"
    end
  end,
}

enemy.states.dive_pause = function(me)  -- steps 2-3: brakes until nearly still (10 px/s), aims
  me:face("player")
  local v_x = me:vx() * (1 - 3 * me:frame_time())
  local v_y = me:vy() * (1 - 3 * me:frame_time())
  me:velocity(v_x, v_y)
  if math.sqrt(v_x * v_x + v_y * v_y) < 10 then
    return "dive"
  end
end

enemy.states.dive = {                   -- step 4: animation 1, at the player at up to 600 px/s
  on_enter = function(me)
    me:play("dive")
    me.cap = 600
    me.ox = 0
    me.oy = 0
  end,
  each_frame = function(me)
    local ex = me:dx("player") + me.ox  -- (from it to its goal point beside / above the player)
    local ey = me:dy("player") + me.oy
    local v_x = me:vx()
    local v_y = me:vy()
    v_x = v_x + (6 * ex - 3 * v_x) * me:frame_time()  -- its steering: 6 x the gap, less 3 x its velocity
    v_y = v_y + (6 * ey - 3 * v_y) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.cap then                  -- its speed limit
      v_x = v_x * me.cap / s
      v_y = v_y * me.cap / s
    end
    me:velocity(v_x, v_y)
    local gap = math.sqrt(ex * ex + ey * ey)
    if gap < 40 or me:time_in_state() > 1.5 then
      return "hover"
    end
  end,
}

enemy.states.strike_close = {           -- strike step 1: to 40-65 px beside the player, level with them (+-10 px)
  on_enter = function(me)
    local side = sign(me:dx("player"))
    if side == 0 then
      side = 1
    end
    me.ox = -side * me:random(40, 65)
    me.oy = me:random(-10, 10)
  end,
  each_frame = function(me)
    me:face("player")
    local ex = me:dx("player") + me.ox  -- (from it to its goal point beside / above the player)
    local ey = me:dy("player") + me.oy
    local v_x = me:vx()
    local v_y = me:vy()
    v_x = v_x + (6 * ex - 3 * v_x) * me:frame_time()  -- its steering: 6 x the gap, less 3 x its velocity
    v_y = v_y + (6 * ey - 3 * v_y) * me:frame_time()
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s > me.cap then                  -- its speed limit
      v_x = v_x * me.cap / s
      v_y = v_y * me.cap / s
    end
    me:velocity(v_x, v_y)
    local gap = math.sqrt(ex * ex + ey * ey)
    if gap < 15 or me:time_in_state() > 3 then
      return "strike"
    end
  end,
}

enemy.states.strike = function(me)      -- steps 2-5: its jointed body's strike, timed (0.4, 0.1, 0.3, then up to 1 s)
  me:velocity(0, 0)
  me:face("player")
  me:wait(0.4)
  me:wait(0.1)
  me:wait(0.3)
  me:wait(1)
  return "hover"
end
