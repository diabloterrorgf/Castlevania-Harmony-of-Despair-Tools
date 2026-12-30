-- Beelzebub (DLL_PsBeel): its own AI, written down (docs/research/ai_copies/DLL_PsBeel.md). Think 0x8BF12620.
-- Director 0x8BF13200 (host only): +17600 0 wait for the move to end, 1 wait 0.5 s, 2 pick; move +17604: 1 swarm
-- 0x8BF12B70, 2 fly wave 0x8BF12DE0, 3 dying 0x8BF13138 (its own death). Its flies are shots (type 11 id 5, our
-- "fly swarm") it keeps steering through its own fly slots: the engine's shots get none of those orders.
-- Its body hangs where it is (no movement of its own).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PsBeel")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {first = false, swarm_n = 0, base = 0, step = 0, rest_swarm = 0, rest_wave = 0, anger = 0, n = 0}

local function div(a, b) return b ~= 0 and a / b or 0 end          -- (by 0: 0)

enemy.states.start = {
  on_enter = function(me)
    me:gravity(false)
    me:velocity(0, 0)
    me.first = true
    me.swarm_n = 8                      -- its swarm size, its anger base, HP step and rests (Hard: 12, 8, 5 %, shorter)
    me.base = 4
    me.step = 12
    me.rest_swarm = 3
    me.rest_wave = 1.5
    if me:hard_mode() then
      me.swarm_n = 12
      me.base = 8
      me.step = 5
      me.rest_swarm = 1.5
      me.rest_wave = 0.5
    end
  end,
  each_frame = function(me)             -- 0x8BF12530: it wakes when a player is in its room, or on a hit
    me:velocity(0, 0)
    if me:was_hit() or me:room("player") == me:room() then
      return "pick"
    end
  end,
}

enemy.states.pick = function(me)
  me:velocity(0, 0)
  me:wait(0.5)
  -- anger +17860 = base + parts lost (not known here: 0) + lost HP / step %, 4..32 (0x8BF11F78)
  me.anger = math.min(me.base + math.floor(div(100 - me:hp_percent(), me.step)), 32)
  if me.first then
    me.first = false
    return "swarm"
  end
  if me.anger >= 8 and me:random_int(0, 9999) < 350 * math.min(me.anger, 18) + 3200 then
    return "swarm"
  end
  return "wave"
end

enemy.states.swarm = {                  -- its swarm: up to 8 flies (12 on Hard) spread over 3 s
  on_enter = function(me)
    me.n = 0
  end,
  each_frame = function(me)
    if me:every(div(3, me.swarm_n)) then
      if me.n < me.swarm_n then
        me:shoot("fly swarm", {x = 0, y = 0})
        me.n = me.n + 1
      end
    end
    if me:time_in_state() >= 3 then
      return "swarm_hover"
    end
  end,
}

enemy.states.swarm_hover = function(me)
  -- its flies hover 9 s around it, gather 1 s, then chase the player until they are gone
  me:wait(10)
  return "swarm_chase"
end

enemy.states.swarm_chase = function(me)
  -- it waits until every fly is gone (no sensor for that: 6 s stand in), then rests 3 s (1.5 s on Hard)
  me:wait(6)
  me:wait(me.rest_swarm)
  return "pick"
end

enemy.states.wave = {                   -- a wave of `anger` flies, one every 0.05 s in the game (at most 8 a second here)
  on_enter = function(me)
    me.n = 0
  end,
  each_frame = function(me)
    if me:every(0.125) then
      if me.n < me.anger then
        me:shoot("fly swarm", {x = 0, y = 0})
        me.n = me.n + 1
      end
    end
    if me.n >= me.anger then
      return "wave_end"
    end
  end,
}

enemy.states.wave_end = function(me)
  -- it waits until every fly is gone (4 s stand in), then rests 1.5 s (0.5 s on Hard)
  me:wait(4)
  me:wait(me.rest_wave)
  return "pick"
end
