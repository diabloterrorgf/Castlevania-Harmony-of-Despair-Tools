-- Killer Fish (DLL_PSkillerf): its own AI, written down (docs/research/ai_copies/DLL_PSkillerf.md). Think 0x88711848,
-- state +17600: 1 rest (in the think), 2 swim 0x88711948 (sub-states +17604: 0 start, 1 speed up, 2 turn, 3 slow
-- down), 3 dying 0x88711CC0. It swims back and forth on its own line, never after the player; its death is its own.
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_PSkillerf")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {top = 0, acc = 0, rest = 0, side = 0, d = 0, swum = 0, spd = 0}

enemy.states.start = function(me)
  me:gravity(false)                     -- (its setup's own: it floats; its wall probes stay its own)
  me.top = 59.94                        -- its top speed, px/s, and its acceleration, px/s each second
  me.acc = 71.856
  me.rest = 2
  if me:hard_mode() then
    me.top = 89.91
    me.acc = 107.784
    me.rest = 1
  end
  me.side = 1                           -- (it starts facing as placed)
  if me:dx("player") < 0 and me:facing_player() then
    me.side = -1
  end
  if me:dx("player") > 0 and not me:facing_player() then
    me.side = -1
  end
  return "resting"
end

enemy.states.resting = function(me)     -- state 1: still for 2 s (1 s on Hard)
  me:velocity(0, 0)
  if me:time_in_state() >= me.rest then
    return "swim"
  end
end

enemy.states.swim = function(me)        -- sub 0: a swim of 2-3 s
  me.d = me:random(0, 1) + 2
  me.swum = 0
  me.spd = 0
  me:play("swim")
  return "speedup"
end

enemy.states.speedup = function(me)     -- sub 1: speeds up to its top speed; a wall ahead stops it and it turns
  if me:wall_ahead() then
    me.spd = 0
    me:velocity(0, 0)
    me:play("turn")
    return "turning"
  end
  me.spd = math.min(me.spd + me.acc * me:frame_time(), me.top)
  me:velocity(me.side * me.spd, 0)
  me.swum = me.swum + me:frame_time()
  if me.swum >= me.d then
    return "slowdown"
  end
end

enemy.states.slowdown = function(me)    -- sub 3: brakes at 2.5 x its acceleration; turns if its swim is not over
  me.spd = me.spd - me.acc * 2.5 * me:frame_time()
  if me.spd <= 0 or me:wall_ahead() then
    me.spd = 0
    me:velocity(0, 0)
    if me.swum < me.d then
      me:play("turn")
      return "turning"
    end
    me:play("rest")
    return "resting"
  end
  me:velocity(me.side * me.spd, 0)
end

enemy.states.turning = function(me)     -- sub 2: its turning animation, then it turns round
  me:velocity(0, 0)
  if me:animation_done() then
    me:turn()
    me.side = -me.side
    me:play("swim")
    if me.d - me.swum < 2 then
      me:play("rest")
      return "resting"
    end
    return "speedup"
  end
end
