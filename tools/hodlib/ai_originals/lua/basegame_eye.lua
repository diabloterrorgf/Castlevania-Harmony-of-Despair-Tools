-- Peeping Eye (eye): its think is sub_822CC4A8, its state +0xF3A4 (0 start, 1 rest, 2 wander, 3 fly, 5 dying);
-- docs/research/ai_copies/eye.md. Its flight (vt+0xB8 sub_822CE178): its velocity turns toward the target point by
-- 0.8 px/s each frame on each axis and is rescaled to a speed that pulses between 40 and 60 px/s (90 px/s each second).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("eye")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {heading = 0, spd = 0, rate = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)

-- state 0 (0x822CD528): its placement's "Start" (0 / 1 rest, 2 wanders from the start)
enemy.states.start = function(me)
  me.heading = me:random(0, 180)        -- (its random heading, 0..pi)
  me.spd = 40
  me.rate = 90
  if me:setting("Start") == 2 then
    return "wander"
  end
  return "rest"
end

enemy.states.rest = {                   -- state 1: animation 0 looped, still; wakes at a player in its room within 150 px each way
  on_enter = function(me)
    me:stop()
    me:play("rest")
  end,
  each_frame = function(me)
    if me:has_player() and math.abs(me:dx("player")) < 150 and math.abs(me:dy("player")) < 150
        and me:room("player") == me:room() then
      return "wake"
    end
  end,
}

enemy.states.wake = {                   -- opens (animation 4 on its body, its parts play 5), then flies
  on_enter = function(me)
    me:play("fly")
    me:wait(0.1)
  end,
  each_frame = function(me)
    if me:animation_done() then         -- 0x822CD0BC: until animation 4 has played through
      return "fly"
    end
  end,
}

enemy.states.wander = function(me)      -- state 2 (sub_822CE5B0): drifts on its random heading; the same wake test
  me:gravity(false)
  local v_x = math.cos(math.rad(me.heading)) * me.spd
  local v_y = math.sin(math.rad(me.heading)) * me.spd
  me:velocity(v_x, v_y)
  if me:has_player() and math.abs(me:dx("player")) < 150 and math.abs(me:dy("player")) < 150
      and me:room("player") == me:room() then
    me:play("fly")
    return "fly"
  end
end

enemy.states.fly = {                    -- state 3 entry (0x822CCACC): collision and gravity off: it flies through walls
  on_enter = function(me)
    me:gravity(false)
    me:walls(false)
    me:play("fly")                      -- animation 4, looped, in flight
  end,
  each_frame = function(me)             -- state 3: its flight toward the player's point
    if me.spd >= 60 then                -- its speed pulses: down 90 px/s each second from 60, up again from 40
      me.rate = -90
    elseif me.spd <= 40 then
      me.rate = 90
    end
    me.spd = me.spd + me.rate * me:frame_time()
    local v_x = me:vx()
    local v_y = me:vy()
    if me:dx("player") > 0 then         -- 0.8 px/s a frame on each axis toward the point
      v_x = v_x + 48 * me:frame_time()
    elseif me:dx("player") < 0 then
      v_x = v_x - 48 * me:frame_time()
    end
    if me:dy("player") > 0 then
      v_y = v_y + 48 * me:frame_time()
    elseif me:dy("player") < 0 then
      v_y = v_y - 48 * me:frame_time()
    end
    local s = math.sqrt(v_x * v_x + v_y * v_y)
    if s < 0.001 then
      v_x = 1
      s = 1
    end
    me:velocity(div(v_x, s) * me.spd, div(v_y, s) * me.spd)
  end,
}
