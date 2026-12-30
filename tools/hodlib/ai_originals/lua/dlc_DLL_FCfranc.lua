-- R. The Creature (DLL_FCfranc): its own AI, written down (docs/research/ai_copies/DLL_FCfranc.md). Think 0x88A11B60,
-- state +17600: 0/1 wait, 2 decide (0x88A12350), 3 walk (0x88A11D10), 4 dash (0x88A11E88), 5 dying (its own code),
-- 6 pause (0x88A11FD0). Every move starts with a pause facing its player; it walks with its back to the player when it
-- backs away. `fresh` marks a state's first frame (its code's "entered" byte).
-- Speeds are pixels a second, lengths pixels, times seconds.
local enemy = hod.enemy("DLL_FCfranc")
enemy.first = "start"
-- its own values (me.<name>) and what they start as
enemy.values = {
  walks = 0, aways = 0, pause_t = 0, lo = 0, hi = 0, spd = 0, side = 0, fresh = false, dir = 0, walk_time = 0,
  cmd = 0, last = 0,
}

enemy.states.start = function(me)       -- its numbers on Normal and on Hard
  me.walks = 0                          -- walks in a row (7: the next move is a dash)
  me.aways = 0                          -- back-offs in a row (at most 3)
  me.pause_t = 1.5                      -- its pause before each move
  me.lo = 1                             -- its walk time, lo..hi s
  me.hi = 2
  me.spd = 50                           -- its walk speed, px/s
  if me:hard_mode() then
    me.pause_t = 1
    me.lo = 0.7
    me.hi = 1.5
    me.spd = 80
  end
  me.side = 1                           -- the side it faces (set at each decision)
  me.fresh = true
  return "wait"
end

enemy.states.wait = function(me)        -- state 1: stands (anim 0) until a player is in its own room
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("stand")
  end
  if me:has_player() and me:room("player") == me:room() then
    me.side = -1                        -- its first move: always a walk, away when the player is under 64 px across
    if me:dx("player") > 0 then
      me.side = 1
    end
    me.dir = me.side
    if math.abs(me:dx("player")) < 64 then
      me.dir = -me.side
    end
    me.walk_time = math.floor(me:random(me.lo, me.hi) * 100) / 100
    me.cmd = 3
    me.fresh = true
    return "pause"
  end
end

enemy.states.decide = function(me)      -- state 2 (one frame): stands (anim 0) and picks its next move
  me:stop()
  me:play("stand")
  if not me:has_player() or me:room("player") ~= me:room() then
    me.cmd = 1                          -- no player in its room: a pause, then the wait
  else
    me.side = -1
    if me:dx("player") > 0 then
      me.side = 1
    end
    me.dir = me.side
    if me.walks >= 7 or me:random_int(0, 9999) < 3000 then
      me.walks = 0                      -- the dash: 30 %, or always after 7 walks in a row
      me.cmd = 4
    else
      me.walks = me.walks + 1
      me.cmd = 3
      me.walk_time = math.floor(me:random(me.lo, me.hi) * 100) / 100
      if me.aways < 3 and math.abs(me:dx("player")) < 64 then
        me.dir = -me.side               -- too close: it backs away (at most 3 times in a row)
        me.aways = me.aways + 1
      else
        me.aways = 0
      end
    end
  end
  me.fresh = true
  return "pause"
end

enemy.states.pause = function(me)       -- state 6: stands (anim 0) facing its player for 1.5 s (1 s on Hard)
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("stand")
    if me.side == 1 then
      me:face("right")
    else
      me:face("left")
    end
  end
  if me:time_in_state() >= me.pause_t then
    me.fresh = true
    if me.cmd == 1 then
      return "wait"
    end
    if me.cmd == 4 then
      return "windup"
    end
    return "walk"
  end
end

-- state 3: anim 1, its walk speed in its walk direction (backwards when it backs away)
enemy.states.walk = function(me)
  if me.fresh then
    me.fresh = false
    me:play("walk")
    me.last = me:dx("home")
  end
  local blocked = me:ledge_ahead()      -- (its floor probe is on the side it faces, even while it backs away)
  if me.dir == me.side and me:wall_ahead() then
    blocked = true
  end
  if me.dir ~= me.side and me:time_in_state() > 0.05 and math.abs(me:dx("home") - me.last) < 0.2 then
    blocked = true                      -- (backing into a wall: no sensor behind it, so it notices it has stopped)
  end
  if blocked then
    me.dir = -me.dir                    -- it reverses without turning around
  end
  me.last = me:dx("home")
  me:velocity(me.dir * me.spd, me:vy())
  if me:time_in_state() >= me.walk_time then
    return "decide"
  end
end

enemy.states.windup = function(me)      -- state 4, first second: stands, anim 1 (played 4 x as fast in the original)
  if me.fresh then
    me.fresh = false
    me:stop()
    me:play("walk")
  end
  if me:time_in_state() >= 1 then
    return "dash"
  end
end

enemy.states.dash = function(me)        -- then 160 px/s toward its player's side for up to 1 s; a wall or ledge ends it
  me:velocity(me.dir * 160, me:vy())
  if me:wall_ahead() or me:ledge_ahead() then
    me:stop()
    return "decide"
  end
  if me:time_in_state() >= 1 then
    return "decide"
  end
end
